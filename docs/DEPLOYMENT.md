# Размещение Judge-helper на PythonAnywhere

Инструкция разворачивает существующий Flask/SQLite проект на сервере PythonAnywhere. После запуска Вера, Настя и Глеб открывают одну HTTPS-ссылку независимо от включённого ноутбука. Каждый регистрирует собственный аккаунт приложения: участники, оценки и протоколы изолированы по владельцу. Общий список участников для нескольких судей в текущей версии не реализован.

## Бесплатный тариф и продление

На 9 декабря 2026 года бесплатный аккаунт предоставляет одно веб-приложение с одним worker, 512 МиБ дискового пространства и сроком активности один месяц. Это подходит для небольшого учебного проекта; доступность без обслуживания на неопределённый срок не обещается. Источник: [Free Accounts Features](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/).

Владелец хостинга должен до истечения срока входить в PythonAnywhere → **Web** и продлевать работу кнопкой **Run until 1 month from today** в разделе срока действия. Проверяйте новую дату после нажатия. Посещения сайта Верой и Настей не заменяют это продление. Если приложение отключилось из-за срока, его нужно снова включить в панели. Порядок продления описан в [официальном пояснении PythonAnywhere](https://blog.pythonanywhere.com/129/) и [ответе поддержки об изменении срока на один месяц](https://www.pythonanywhere.com/forums/topic/36545/).

## 1. Загрузить код и установить рабочие зависимости

Создайте бесплатный аккаунт PythonAnywhere или войдите в существующий. Его пароль остаётся у владельца хостинга; коллегам достаточно аккаунтов внутри Judge-helper. Откройте **Consoles → Bash** и выполните:

```bash
git clone https://github.com/onetaper-gleb/Judge-helper.git ~/Judge-helper
cd ~/Judge-helper
python3.12 -m venv ~/.virtualenvs/judge-helper
source ~/.virtualenvs/judge-helper/bin/activate
python -m pip install --no-cache-dir -r requirements.txt -c requirements-lock.txt
python -m pip check
```

Если репозиторий уже загружен в этот каталог, вместо повторного клонирования перейдите в него и выполните `git pull --ff-only`. В GitHub должны быть опубликованы `wsgi.py` и эта инструкция.

Команда устанавливает только зависимости из `requirements.txt`, используя lock-файл как ограничения версий. Не устанавливайте весь `requirements-lock.txt` через `-r`: он включает инструменты разработки. На сервере не нужны Playwright, браузеры, pytest, покрытие, локальная `.venv` и артефакты тестов. Это сохраняет место в пределах 512 МиБ. Шрифт для кириллического PDF уже находится в репозитории.

Если Python 3.12 недоступен для вашего системного образа, выберите доступную совместимую версию Python не ниже 3.12 и используйте её одновременно при создании окружения и веб-приложения. Не выбирайте разные версии на этих двух этапах.

## 2. Создать веб-приложение

Откройте **Web → Add a new web app**, подтвердите бесплатный адрес и выберите **Manual configuration → Python 3.12**. Готовый шаблон Flask не требуется: код уже существует. В поле **Virtualenv** укажите полный путь:

```text
/home/USERNAME/.virtualenvs/judge-helper
```

Здесь и далее замените `USERNAME` на точное имя вашего аккаунта PythonAnywhere. В полях **Source code** и **Working directory** укажите `/home/USERNAME/Judge-helper`. Порядок настройки существующего Flask-приложения приведён в [официальной инструкции PythonAnywhere](https://help.pythonanywhere.com/pages/Flask/).

Откройте ссылку **WSGI configuration file** на странице Web. Замените шаблонное содержимое этого файла следующим кодом:

```python
import sys

repository = "/home/USERNAME/Judge-helper"
if repository not in sys.path:
    sys.path.insert(0, repository)

from wsgi import application
```

Это файл конфигурации PythonAnywhere из панели Web, обычно в `/var/www/`; он импортирует корневой `wsgi.py` репозитория. Не вставляйте этот код вместо самого репозиторного `wsgi.py`.

При необходимости задайте в **Static files** только `/static/` → `/home/USERNAME/Judge-helper/judge_helper/static`. Flask также умеет обслуживать эти ресурсы самостоятельно. Каталог `instance` через Static files не подключайте.

## 3. Включить HTTPS и запустить

На странице Web включите **Force HTTPS**, затем нажмите **Reload**. Встроенный адрес открывайте по HTTPS, например `https://USERNAME.pythonanywhere.com/`; если панель выдала другой домен, используйте именно его. Настройка перенаправления описана в [Forcing HTTPS](https://help.pythonanywhere.com/pages/ForcingHTTPS/).

В `wsgi.py` включён `SESSION_COOKIE_SECURE=True`: сессионная cookie отправляется браузером только по HTTPS. Сам WSGI-файл не выдаёт сертификат; HTTPS и перенаправление обеспечивает хостинг. Не запускайте здесь `python run.py`, Flask development server или отдельный Waitress в Bash-консоли: веб-запросы обслуживает WSGI-приложение из панели Web.

При первом импорте приложение создаёт на сервере:

```text
/home/USERNAME/Judge-helper/instance/secret.key
/home/USERNAME/Judge-helper/instance/judge-helper.sqlite
```

Случайный ключ сохраняется между Reload, как и SQLite. Не удаляйте `instance` при обновлениях и не создавайте новый ключ при каждом запуске. Локальная база и локальные ключи на хостинг не копируются: новое размещение начинает работу с пустой базой. В Git не должны попадать базы, ключи и пароли пользователей.

## 4. Проверить ссылку и создать аккаунты

1. Откройте HTTPS-адрес `/health`: ожидается `{"status":"ok"}`.
2. На главной странице зарегистрируйте свой аккаунт. Пароль: 10–128 символов, строчная и заглавная буквы и цифра.
3. Добавьте пробного участника, выставьте оценки, откройте результаты и скачайте PDF. Перезагрузите страницу и убедитесь, что данные сохранены.
4. Откройте сайт на другом устройстве или в приватном окне и зарегистрируйте второй пробный аккаунт. Его список участников должен быть пустым; после проверки выйдите из пробного аккаунта.
5. Передайте Вере и Насте HTTPS-ссылку. Каждая регистрирует свой аккаунт и свой пароль. Пароль от PythonAnywhere или чужого аккаунта Judge-helper передавать не требуется.

Проверка в другом окне подтверждает текущую модель отдельных рабочих мест судей. Она не превращает приложение в систему общего редактирования соревнования.

## Обновление и сохранность данных

Перед обновлением сохраните резервную копию серверной SQLite через SQLite Backup API. В Bash-консоли с активированным окружением, из каталога проекта:

```bash
mkdir -p ~/judge-helper-backups
python - <<'PY'
from datetime import datetime
from pathlib import Path
import sqlite3

database = Path("instance/judge-helper.sqlite").resolve()
if not database.is_file():
    raise SystemExit("Серверная база ещё не создана")
backup = Path.home() / "judge-helper-backups" / (datetime.now().strftime("%Y%m%d-%H%M%S") + ".sqlite")
source = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
destination = sqlite3.connect(backup)
try:
    source.backup(destination)
    if destination.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("Проверка резервной копии не пройдена")
finally:
    destination.close()
    source.close()
print(backup)
PY
git pull --ff-only
python -m pip install --no-cache-dir -r requirements.txt -c requirements-lock.txt
```

Затем нажмите **Web → Reload** и снова проверьте `/health`. Скачайте проверенную резервную копию через Files в защищённое место: копии на том же аккаунте расходуют его 512 МиБ и не защищают от потери самого аккаунта. Резервная копия содержит персональные данные и хеши паролей; публичную ссылку на неё не создавайте. Дополнительные меры описаны в [SECURITY.md](SECURITY.md).

Если сайт отвечает ошибкой, откройте **Web → Log files → Error log**: сначала проверьте имя аккаунта в путях, выбранную версию Python и путь Virtualenv. Ошибка входа после успешной загрузки страницы часто означает открытый HTTP-адрес вместо HTTPS. Если на диске заканчивается место, проверьте объём логов, резервных копий и лишних окружений; рабочую SQLite и ключ не удаляйте.
