# Информационная система сопровождения ВКР

Учебный проект: веб-приложение для учёта тем выпускных квалификационных работ, плана этапов,
сроков и замечаний руководителя. Сделано в объёме, который реально уложить в **одну неделю**.

## Что умеет (минимум)

- Вход по логину и паролю; три роли: **студент**, **руководитель**, **администратор**.
- Темы ВКР: создать, посмотреть, назначить студента и руководителя.
- План этапов: 6–8 этапов с плановой датой, статусом и процентом готовности.
- Автоматическая просрочка: плановая дата прошла, а фактическая не указана.
- Замечание руководителя и ссылка на материал по этапу.
- Личный кабинет: прогресс, ближайшие дедлайны и просроченные этапы.

Подробный план — в [ROADMAP.md](ROADMAP.md), отчёт по заданию — в [ОТЧЁТ.md](ОТЧЁТ.md).

## Стек

| Часть | Что используем |
|---|---|
| Backend | Python 3.12, Django 6.0 |
| Frontend | Django Templates, Bootstrap 5, немного JavaScript |
| БД | SQLite (быстрый старт) / PostgreSQL 16 (по желанию) |
| Контроль версий | Git + GitHub |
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

Открыть: http://127.0.0.1:8000/

### Тесты

```bash
python manage.py test core -v 1
```

6 функциональных тестов покрывают вход и роли, доступ к темам, автосоздание плана этапов,
определение просрочки и сохранение замечаний/материалов.

### Демо-аккаунты (после `seed_demo`)

| Роль | Логин | Пароль |
|---|---|---|
| Студент | `student` | `student12345` |
| Руководитель | `supervisor` | `supervisor12345` |
| Администратор | `admin` | `admin12345` |

## Таблицы в БД

Обязательный минимум (7 таблиц): `core_user` (пользователи), `core_role` (роли),
`core_group` (учебные группы), `core_topic` (темы ВКР), `core_stage` (шаблон этапов),
`core_workstage` (этапы конкретной ВКР), `core_stagecomment` (замечания).

В MVP additionally создаются: `core_stagestatus` (справочник статусов), `core_material`
(файлы и ссылки), `core_notification` (уведомления), `core_activitylog` (журнал действий).
Полный состав и поля — в [ОТЧЁТ.md](ОТЧЁТ.md), раздел 2.

## Переключение на PostgreSQL (не обязательно для первой недели)

1. Установить PostgreSQL 16, создать базу `vkr_db`.
2. В `.env` заменить `DB_ENGINE=sqlite` на `DB_ENGINE=postgres` и заполнить `DB_NAME`,
   `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`.
3. Выполнить `python manage.py migrate` и `python manage.py seed_demo`.

## Структура проекта

- `config/` — настройки Django (`settings.py`, `urls.py`).
- `core/` — приложение: модели, формы, представления, шаблоны.
- `core/management/commands/seed_demo.py` — демо-данные для показа.
- `requirements.txt` — зависимости; `.env.example` — пример настроек.

## Автор

Сепетджян Артур Армемнович, группа 9/4-РПО-23/1.
