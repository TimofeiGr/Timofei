# Pokemon Dream Shop

## Функции администратора

Администратор входит через `/admin/login`, создаёт, редактирует и скрывает товары,
а также меняет статус заказа: `Новый`, `Обработан` или `Отменен`.

Перед запуском задайте пароль администратора в PowerShell командой
`$env:ADMIN_PASSWORD = Read-Host -MaskInput` (PowerShell 7) или через настройки
переменных среды Windows. Логин по умолчанию — `admin`. Без настройки пароля
каталог доступен, вход администратора отключён.

Учебная информационная система интернет-магазина на Python и SQL.
Поддерживаемая и проверенная среда: Windows, Python 3.12, Flask 3.0.3, SQLite.

## Запуск магазина

Откройте терминал в папке проекта:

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
Не удаляйте его, если нужно сохранить доступ к заказам текущего браузера.

## Что работает

Каталог, поиск без учёта регистра русских букв, категории, полная карточка с фото,
корзина и изменение количества, оформление заказа, список заказов этого браузера.
Бесценный сон не продаётся независимо от его названия. Цена заказа сохраняется
как снимок; новая цена требует повторного подтверждения. Повторная отправка одной
подписанной формы не создаёт второй заказ в течение срока действия формы (15 минут).

После обновления старые заказы сохранены в БД, но не показываются всем посетителям:
у них нет владельца сессии. Новые видны только браузеру, который их создал.
Это не личный кабинет: после удаления cookie или на другом устройстве доступ
к своим заказам не восстанавливается. Не используйте реальные персональные данные.

## Конфигурация

- DATABASE_PATH — путь к SQLite, по умолчанию database/shop.db.
- SECRET_KEY — секрет подписи; для SHOP_ENV=production обязателен.
- SHOP_ENV — local (по умолчанию), e2e (тестовый контур), production.
- COOKIE_SECURE=1 — только для HTTPS.

Переменные устанавливаются в окружении терминала, а не автоматически читаются из .env.
Пример: $env:DATABASE_PATH='C:\full\path\test.db'.
Секрет нельзя помещать в Git или передавать другим людям.
Flask development server не предназначен для публикации магазина в интернете.

## Скрипты проекта

Запускайте команды из папки магазина. Для файлов `.py` используйте Python из `.venv`.

| Скрипт | Назначение |
| --- | --- |
| [`tools/run_checks.py`](tools/run_checks.py) | Запускает локальные тесты или сквозные HTTP-тесты с флагом `--external` и сохраняет результаты. |
| [`tools/prepare_e2e.py`](tools/prepare_e2e.py) | Создаёт новую тестовую базу SQLite в `artifacts/`. |
| [`tools/load_check.py`](tools/load_check.py) | Измеряет время ответа страниц каталога под нагрузкой. |
| [`tools/verify_migration.py`](tools/verify_migration.py) | Применяет миграцию к существующей базе и проверяет сохранность исходных данных. |
| [`tools/package_project.py`](tools/package_project.py) | Собирает ZIP-архивы исходников и приложения в `dist/`. |
| [`tools/verify_package.py`](tools/verify_package.py) | Проверяет запуск приложения из ZIP-архива в отдельном окружении. |
| [`tools/collect_results.py`](tools/collect_results.py) | Собирает результаты проверок в общий отчёт. |
| [`infra/runner.py`](infra/runner.py) | Запускает локальную сборку и выкладку, показывает состояние и позволяет откатить версию. |
| [`infra/status.ps1`](infra/status.ps1) | Показывает состояние локальных контуров Staging и Production. |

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
