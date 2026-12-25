# Информационная система сопровождения ВКР

Учебный проект: веб-приложение для учёта тем выпускных квалификационных работ, плана этапов,
сроков, замечаний руководителя, допуска к защите и контрольных мероприятий. Базовый объём уложен
в **одну неделю**, затем проект расширен дополнительными функциями без изменения основной архитектуры.

## Что умеет

**Базовый MVP:**
- Вход по логину и паролю; роли: **студент**, **руководитель**, **администратор**
  (позже добавлена роль **нормоконтролёр**).
- Темы ВКР: создать, посмотреть, назначить студента и руководителя, отфильтровать.
- План этапов: 17 этапов по шаблону с плановой/фактической датой, статусом и процентом готовности.
- Автоматическая просрочка: плановая дата прошла, а фактическая не указана.
- Замечания и материалы (файл или ссылка) по этапу, проверка материала руководителем.
- Личный кабинет: прогресс, ближайшие дедлайны и просроченные этапы.

**Расширенные функции:**
- Регистрация и интерактивный онбординг для новых пользователей.
- Согласование темы: заявка студента -> утверждение или отклонение руководителем с историей решения.
- Календарь дедлайнов с фильтром по группе/студенту и экспортом в `.ics`.
- Центр контроля сроков: фильтры, поиск, массовый сдвиг дат, массовые напоминания,
  сводная таблица «студент x этап».
- История изменений этапа (кто и когда менял дату, прогресс и статус), версии материалов.
- Уведомления о сроках и смене статуса, настройки напоминаний, команда `send_deadline_reminders`,
  опциональная отправка на email (`EMAIL_NOTIFY_ENABLED=True`).
- Отчёты: экспорт в Excel (`.xlsx`), настоящий PDF через WeasyPrint, печатная версия,
  аналитика прогресса и **SVG-диаграммы** (без внешних CDN, работают офлайн и в PDF).
- Журнал действий с поиском, фильтрами и **пагинацией** (30 записей на страницу).
- Контрольные мероприятия (нормоконтроль, предзащита, защита), **чек-лист готовности к защите**
  и оформление допуска, **единый таймлайн темы**.
- **Расписание защит** с фильтрами, экспортом `.ics` и итоговой ведомостью `.xlsx`.
- **Импорт плана этапов из Excel** (`.xlsx`) и скачивание готового шаблона.
- **Передача темы другому руководителю** с историей и уведомлениями; лимит тем на руководителя
  (`MAX_TOPICS_PER_SUPERVISOR`).
- **Безопасность:** ограничение частоты неудачных входов (`LOGIN_FAIL_LIMIT`/`LOGIN_FAIL_WINDOW`),
  проверка MIME и сигнатуры загружаемых файлов, журнализация входов, базовые HTTP-заголовки,
  валидация паролей Django и `PasswordChangeForm`.
- **ER-диаграмма** базы данных: `python manage.py er_diagram` создаёт `docs/ER_DIAGRAM.md`
  (Mermaid) и `docs/er_diagram.html` (автономная SVG-схема).

Подробный план — в [ROADMAP.md](ROADMAP.md), отчёт по заданию — в [ОТЧЁТ.md](ОТЧЁТ.md).

## Стек

| Часть | Что используем |
|---|---|
| Backend | Python 3.12, Django 6.0 |
| Frontend | Django Templates, Bootstrap 5, JavaScript, SVG-диаграммы |
| БД | SQLite (быстрый старт) / PostgreSQL 16 (по желанию) |
| PDF/Excel | WeasyPrint, openpyxl |
| Тесты | `manage.py test`, coverage |
| Контейнеры | Docker, Docker Compose |
| Контроль версий | Git + GitHub, GitHub Actions CI |
| Окружение | python-dotenv (`.env`), VS Code |

## Быстрый запуск

```bash
# 1. Клонировать репозиторий
git clone https://github.com/Art97GOD/diplom.git
cd vkr_system

# 2. Виртуальное окружение
python -m venv venv
source venv/bin/activate          # Linux/macOS
venv\Scripts\activate             # Windows

# 3. Зависимости и настройки
pip install -r requirements.txt
cp .env.example .env              # Windows: copy .env.example .env

# 4. База, демо-данные, запуск
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Для PDF-экспорта в Linux дополнительно нужны системные библиотеки WeasyPrint
(`libpango-1.0-0`, `libcairo2`, `libgdk-pixbuf-2.0-0`, `fonts-dejavu-core`),
они уже включены в `Dockerfile`.

Открыть: http://127.0.0.1:8000/

### Запуск через Docker (проверка контейнеризации)

```bash
# Базовый вариант: SQLite на постоянном томе, http://localhost:8000
docker compose up --build

# Вариант с PostgreSQL: http://localhost:8001
docker compose --profile postgres up --build

# Остановка
docker compose down                       # добавить --volumes для удаления данных
```

При старте контейнер сам выполняет `migrate` и `seed_demo`, поэтому демо-аккаунты доступны сразу.
`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, лимит тем и параметры почты передаются через переменные
окружения (или `.env` рядом с `docker-compose.yml`).

### Тесты и покрытие

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test core -v 1

coverage run manage.py test core
coverage report -m                # около 87% покрытия кода приложения
```

35 функциональных тестов покрывают вход и ограничение попыток, роли (включая нормоконтролёра),
доступ к темам, автосоздание плана этапов, просрочки, регистрацию и онбординг, уведомления и почту,
массовые действия и напоминания, импорт Excel, расписание защит и экспорт XLSX/PDF/ICS,
диаграммы, чек-лист допуска, передачу темы, таймлайн, пагинацию журнала, проверку файлов,
лимит тем, заголовки безопасности, ER-диаграмму и админ-панель.
Те же тесты проходят внутри Docker в профилях SQLite и PostgreSQL.

### Демо-аккаунты (после `seed_demo`)

| Роль | Логин | Пароль |
|---|---|---|
| Студент | `student` | `student12345` |
| Студент (2-я тема) | `student2` | `student12345` |
| Руководитель | `supervisor` | `supervisor12345` |
| Администратор | `admin` | `admin12345` |
| Нормоконтролёр | `normocontrol` | `normocontrol12345` |

### Автоматические напоминания

Команду `python manage.py send_deadline_reminders` можно запускать по расписанию (пример — `cron_example.txt`):
ежедневно в 09:00 создаёт внутренние уведомления о приближающихся и просроченных сроках.

### Переменные окружения (`.env`)

`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`,
`DB_HOST`, `DB_PORT`, `EMAIL_NOTIFY_ENABLED`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `MAX_TOPICS_PER_SUPERVISOR`,
`LOGIN_FAIL_LIMIT`, `LOGIN_FAIL_WINDOW`.

## Таблицы в БД

Обязательный минимум (7 таблиц): `core_user` (пользователи), `core_role` (роли),
`core_group` (учебные группы), `core_topic` (темы ВКР), `core_stage` (шаблон этапов),
`core_workstage` (этапы конкретной ВКР), `core_stagecomment` (замечания).

Дополнительно: `core_stagestatus`, `core_material`, `core_notification`, `core_activitylog`,
`core_milestone`, `core_remindersetting`, `core_stagechange`.
Полный состав, поля и связи — в [ОТЧЁТ.md](ОТЧЁТ.md), раздел 2, и в `docs/ER_DIAGRAM.md`.

## Переключение на PostgreSQL (не обязательно для первой недели)

1. Установить PostgreSQL 16, создать базу `vkr_db`.
2. В `.env` заменить `DB_ENGINE=sqlite` на `DB_ENGINE=postgres` и заполнить `DB_NAME`,
   `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
3. Выполнить `python manage.py migrate` и `python manage.py seed_demo`.

## Структура проекта

- `config/` — настройки Django (`settings.py`, `urls.py`).
- `core/` — приложение: модели, формы, представления, шаблоны, диаграммы, тесты.
- `core/charts.py` — генерация SVG-диаграмм без внешних библиотек.
- `core/management/commands/seed_demo.py` — демо-данные для показа.
- `core/management/commands/er_diagram.py` — построение ER-диаграммы (Mermaid + HTML/SVG).
- `core/management/commands/send_deadline_reminders.py` — напоминания по расписанию.
- `docs/` — ER-диаграмма (`ER_DIAGRAM.md`, `er_diagram.html`).
- `Dockerfile`, `docker-compose.yml`, `.dockerignore` — запуск в контейнерах.
- `.github/workflows/ci.yml` — CI: проверки, миграции и тесты с покрытием.
- `cron_example.txt` — пример расписания напоминаний.
- `requirements.txt`, `.coveragerc`, `.env.example` — зависимости и примеры настроек.

## Автор

Сепетджян Артур Армемнович, группа 9/4-РПО-23/1.
