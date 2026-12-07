"""CSRF uses Flask-WTF; quotes use timestamped itsdangerous signatures."""

import secrets

from flask_wtf.csrf import CSRFProtect
from itsdangerous import BadSignature, URLSafeTimedSerializer

from errors import ValidationError

csrf = CSRFProtect()


def owner_token(session):
    if not isinstance(session.get("owner_token"), str) or len(session["owner_token"]) < 32:
        session["owner_token"] = secrets.token_hex(24)
    return session["owner_token"]


class QuoteSigner:
    def __init__(self, secret):
        self.serializer = URLSafeTimedSerializer(secret, salt="checkout-quote-v1")

    def sign(self, items, owner):
        return self.serializer.dumps(dict(items=items, owner=owner, key=secrets.token_hex(24)))

    def read(self, token, owner):
        try:
            data = self.serializer.loads(token, max_age=900)
            if (
                not isinstance(data, dict)
                or data.get("owner") != owner
                or not isinstance(data.get("items"), list)
                or not isinstance(data.get("key"), str)
            ):
                raise BadSignature("Wrong quote")
            return data
        except (BadSignature, TypeError):
            raise ValidationError(
                "Подтверждение устарело или повреждено. Проверьте состав заказа ещё раз."
            ) from None
