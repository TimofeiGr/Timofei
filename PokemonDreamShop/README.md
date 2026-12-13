# Pokemon Dream Shop

Учебный интернет-магазин покемонов и снов на Python. На странице товара можно посмотреть фото, прочитать описание и добавить товар в корзину. У особого сна вместо цены стоит «Бесценно»: его карточку можно посмотреть.

Например, покупатель добавляет двух Пикачу и оформляет заказ. Магазин считает сумму, сохраняет покупку в SQLite и показывает номер заказа. Администратор открывает заказ в своей панели и видит товары, количество и цены.

## Как войти администратору

Администратор входит через `/admin/login`, создаёт, редактирует и скрывает товары,
а также меняет статус заказа: `Новый`, `Обработан` или `Отменен`.

После установки зависимостей задайте пароль в PowerShell. Команда запросит его со скрытым вводом и передаст приложению только хеш scrypt. Запускайте Flask в том же терминале. Логин по умолчанию — `admin`.

```powershell
$env:ADMIN_PASSWORD_HASH = .\.venv\Scripts\python.exe -c "from getpass import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass('Admin password: '), method='scrypt'))"
```

Для запуска на Windows понадобится Python 3.12. Flask выводит страницы магазина, а SQLite хранит товары и заказы.

## Запуск магазина

Откройте PowerShell в папке PokemonDreamShop, где находится app.py. Выполните команды по очереди.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app init-db
.\.venv\Scripts\python.exe -m flask --app app run --no-debug --port 5000
```

Откройте http://127.0.0.1:5000/ и оставьте терминал работающим.
Укажите другой порт, если 5000 занят. Для запуска не нужен VS Code.
Для повторного запуска достаточно последней команды.

При первом запуске создаётся база с 7 демонстрационными товарами.
Существующая база не пересоздаётся: миграция добавляет поля и делает резервную
копию в database/backups. Локальный случайный ключ хранится в instance/local-secret.
Он используется для проверки подписи сессии.

## Что работает

Покупатель может найти товар по части названия или выбрать категорию. В корзине можно изменить количество и сразу увидеть новую сумму. Если администратор поменял цену, магазин попросит подтвердить покупку ещё раз. Если одну и ту же форму отправить повторно в течение 15 минут, заказ сохранится один раз.

После покупки покупатель получает номер заказа. История, контакты и состав всех заказов доступны только через панель администратора. Цена вводится в рублях (например, 12,35) и записывается целым числом копеек. Для старой базы при первом запуске создаётся резервная копия, суммы переводятся один раз.

## Где искать нужный код

- В `templates` находятся страницы каталога, товара, корзины и панели администратора.
- В `static` лежат фотографии и оформление магазина.
- В `services.py` описано, что происходит при добавлении в корзину и оформлении заказа.
- В `repositories.py` находятся SQL-запросы, а в `database/schema.sql` — описание таблиц.

## Конфигурация

- DATABASE_PATH — путь к SQLite, по умолчанию database/shop.db.
- SECRET_KEY — секрет подписи; для SHOP_ENV=production обязателен.
- SHOP_ENV — local (по умолчанию), e2e (тестовый контур), production.
- COOKIE_SECURE=1 — только для HTTPS.

Переменные устанавливаются в окружении терминала, а не автоматически читаются из .env.
Пример: $env:DATABASE_PATH='C:\full\path\test.db'.
Секрет нельзя помещать в Git или передавать другим людям.
Flask development server не предназначен для публикации магазина в интернете.

## Проверки кода и unit-тесты

Нужен исходный комплект (shop-source.zip), а не только сборка приложения:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -v
.\.venv\Scripts\python.exe -m unittest discover -s tests/integration -v
.\.venv\Scripts\python.exe -m unittest test_product_detail -v
```

Unit-тесты не требуют сервера, сети и базы данных: зависимости подменены.
Интеграционные тесты используют отдельные временные базы внутри artifacts/tmp.
Ожидаемые ERROR-строки в проверках отказа БД относятся к специально вызванному сбою.

## Сквозные HTTP-тесты

1. Создайте новую базу (существующий файл скрипт не удаляет):

```powershell
.\.venv\Scripts\python.exe tools/prepare_e2e.py artifacts/e2e-run-NEW.db
$env:DATABASE_PATH=(Resolve-Path artifacts/e2e-run-NEW.db).Path
$env:SECRET_KEY='test-environment-only-change-me'
$env:SHOP_ENV='e2e'
.\.venv\Scripts\python.exe -m flask --app app run --no-debug --port 5051
```

2. В ДРУГОМ терминале запустите тесты против уже работающего контура:

```powershell
$env:E2E_BASE_URL='http://127.0.0.1:5051'
.\.venv\Scripts\python.exe -m unittest discover -s tests/e2e -v
.\.venv\Scripts\python.exe tools/load_check.py --base-url $env:E2E_BASE_URL
```

E2E-набор не запускает приложение и не обращается к БД напрямую. Он отказывается
выполнять записи, если сервер не сообщает SHOP_ENV=e2e. Тот же адрес можно заменить
адресом разрешённого Staging-контура. Для воспроизводимого нового прогона остановите
тестовый сервер, выберите НОВОЕ имя БД, подготовьте её и запустите сервер заново.
Не запускайте изменяющие тесты на основном магазине. Не копируйте тестовые
SECRET_KEY и SHOP_ENV в настройки рабочего магазина.

## Дополнительная браузерная проверка

Нужны Node.js и Microsoft Edge:

```powershell
cd tests/e2e
npm install
$env:E2E_BASE_URL='http://127.0.0.1:5051'
npm run browser
```

Вместо Edge можно указать BROWSER_CHANNEL=chrome при установленном Chrome.
Этот набор отдельно от основной сборки проверяет интерфейс, увеличение фото,
оформление и мобильные размеры. HTTP E2E не требует Node.js.

## Измерение покрытия

```powershell
.\.venv\Scripts\python.exe -m coverage run -m unittest discover -s tests/unit
.\.venv\Scripts\python.exe -m coverage run -a -m unittest discover -s tests/integration
.\.venv\Scripts\python.exe -m coverage run -a -m unittest test_product_detail
.\.venv\Scripts\python.exe -m coverage report
```

Предупреждение coverage о ещё не импортированных модулях после первого набора
ожидаемо: полная метрика получается после всех трёх команд.

## Структура и ограничения

routes → services/policy/models → repositories/db. cart_store изолирует сессию,
security — CSRF и подписанное подтверждение, config — настройки, seed — начальный каталог.
Схема и SQL остаются явными, без ORM. Подробности в docs/development.md и docs/testing.md.

Нет оплаты, доставки, восстановления аккаунта и промышленного
развёртывания. Локальная нагрузочная проверка не заменяет проверку производительности
на хостинге. Резервные копии и рабочая база не входят в архивы приложения.
Права на сторонние иллюстрации остаются у правообладателей.
