# Требования и прослеживаемость Judge-helper

Учебный проект по дисциплине «Технологии тестирования и верификации программных кодов». Основание: предоставленный заказчиком файл «Требования.txt», РПД 2026 и презентация «Тестирование». Этот документ переводит исходные расплывчатые формулировки в проверяемые условия. Допущения ниже относятся к учебной реализации и не заменяют регламент конкретного вида спорта.

## Согласованный объём

Приложение работает в браузере. Каждый зарегистрированный судья ведёт собственный список участников и собственные оценки. По дополнительному указанию заказчика исключены вход через Google и отправка писем; восстановление пароля по email также исключено. Уведомления существуют внутри приложения. Нет заявлений о работе на всех телефонах, сертифицированном спортивном судействе или готовности к промышленной эксплуатации.

## Принятые правила

1. Email очищается от пробелов по краям и приводится к нижнему регистру. Повторная регистрация того же email запрещена.
2. Пароль содержит от 10 до 128 символов, хотя бы одну строчную букву, заглавную букву и цифру. В БД хранится хеш, а не исходный пароль.
3. После пяти неверных попыток входа адрес блокируется на 15 минут. Следующий запрос во время блокировки получает HTTP 429.
4. Имя и фамилия после удаления внешних пробелов содержат от 1 до 80 символов. Комментарий — не более 1000 символов. Управляющие символы Unicode категории `Cc`, включая NUL, в этих полях запрещены.
5. Категории: `Дети`, `Юниоры`, `Взрослые`, `Ветераны`. Возрастные границы исходное ТЗ не задаёт; категория вводится судьёй, возраст не проверяется.
6. Техника и артистизм — числа от 0 до 10 включительно, не более двух десятичных знаков. В HTTP API десятичный разделитель — точка. Логические значения, NaN, бесконечность и экспоненциальная строковая запись не принимаются.
7. Оценки хранятся целыми сотыми. Итог — `(техника + артистизм) / 2`, округление до сотых `ROUND_HALF_UP`: `8.00` и `8.01` дают `8.01`. Новая оценка заменяет предыдущую.
8. В результатах и протоколе участвуют только оценённые участники. Места присваиваются отдельно внутри каждой категории: при равных итогах `1, 1, 3`. Равные результаты упорядочиваются по фамилии, имени и ID. Сортировка по имени сохраняет вычисленные места.
9. Добавление участника и сохранение оценки создают внутренние уведомления, если они включены. Отключение предотвращает создание новых событий; прежние уведомления сохраняются.
10. PDF содержит дату формирования, email судьи, категории, оценки, места, номера страниц и поля для подписей. Юридическая значимость и форма конкретной спортивной федерации не подтверждены.
11. SQLite хранит данные между запусками. Изменения участника и связанной оценки выполняются транзакционно; удаление участника удаляет его оценку. Это не заменяет резервное копирование.

## Функциональные требования и автотесты

Все приведённые имена — функции в репозитории. В тестах с несколькими наборами входных данных один собранный pytest-тест может проверять несколько классов эквивалентности.

| ID | Требование и критерий приёмки | Проверка |
| --- | --- | --- |
| FR-01 | Регистрация создаёт аккаунт и открывает сессию; повтор email даёт 409 | `tests/test_auth.py::test_registration_creates_account_and_logs_in`, `test_duplicate_email_is_case_insensitive` |
| FR-02 | Некорректный email, слабый пароль и превышение длины отклоняются с 400 | `tests/test_auth.py::test_invalid_emails_rejected`, `test_password_equivalence_classes`, `test_overlong_password_rejected` |
| FR-03 | Вход подтверждает пароль; выход закрывает сессию | `tests/test_auth.py::test_login_succeeds_after_logout`, `test_wrong_password_does_not_authenticate`, `test_logout_clears_identity` |
| FR-04 | Перебор пароля ограничен пятью попытками и 15 минутами | `tests/test_auth.py::test_five_failed_attempts_lock_next_login`, `test_expired_lock_allows_login` |
| FR-05 | Можно добавить участника с именем, фамилией, категорией и комментарием | `tests/test_competition.py::test_add_participant_trims_fields`, `test_all_categories_accepted` |
| FR-06 | Обязательные поля, длины и отсутствие управляющих символов проверяются до записи в БД | `tests/test_competition.py::test_participant_required_fields`, `test_participant_name_boundaries`, `test_unknown_category_rejected`, `test_comment_boundaries` |
| FR-07 | Редактирование сохраняет неизменённые поля; удаление удаляет оценку | `tests/test_competition.py::test_patch_preserves_unspecified_fields`, `test_invalid_patch_does_not_partially_update`, `test_delete_removes_participant_and_score` |
| FR-08 | Две оценки принимаются только в диапазоне 0..10 с точностью до сотых | `tests/test_competition.py::test_score_lower_boundary`, `test_score_upper_boundary`, `test_score_exact_hundredths`, `test_score_rejects_outside_and_non_numeric_values` |
| FR-09 | Итог — среднее с HALF_UP; повторное оценивание заменяет запись | `tests/test_competition.py::test_total_rounds_halves_up`, `test_score_endpoint_accepts_inclusive_boundaries`, `test_rescore_replaces_without_duplicate`, `test_invalid_score_preserves_existing_score` |
| FR-10 | Результаты не содержат неоценённых; поддерживают сортировку и фильтр | `tests/test_competition.py::test_results_exclude_unscored_and_sort_descending`, `test_category_filter_and_independent_ranks` |
| FR-11 | Равные результаты дают места 1,1,3 внутри категории | `tests/test_competition.py::test_ties_use_competition_ranking_and_stable_names` |
| FR-12 | Скачивается PDF с кириллицей, оценками и полями подписей; пустой протокол запрещён | `tests/test_reporting.py::test_pdf_contains_cyrillic_scores_and_signature_fields`, `test_empty_protocol_is_rejected`, `test_pdf_category_filter_excludes_other_categories` |
| FR-13 | PDF корректно переносит длинные имена и большой список | `tests/test_reporting.py::test_large_protocol_paginates_and_keeps_last_participant`, `test_long_names_are_wrapped_without_losing_text` |
| FR-14 | События доступны в ленте, новые сверху; их можно отметить прочитанными | `tests/test_reporting.py::test_notification_feed_is_newest_first_and_has_event_messages`, `test_read_all_marks_every_own_notification` |
| FR-15 | Настройка отключает и повторно включает создание уведомлений | `tests/test_reporting.py::test_disabling_notifications_prevents_new_events`, `test_reenabling_notifications_restores_event_creation`, `test_notification_preference_requires_a_json_boolean` |
| FR-16 | Чужие участники, результаты, протоколы и уведомления недоступны | `tests/test_competition.py::test_other_judge_cannot_read_modify_score_or_delete`, `tests/test_reporting.py::test_protocol_notifications_and_preferences_are_isolated`, `tests/test_auth.py::test_sessions_do_not_leak_between_clients` |

## Нефункциональные требования

Подтверждённый локальный прогон 9 декабря 2026 года: 72 passed in 18.85s, включая все шесть браузерных тестов; пропусков нет. Совокупное покрытие Python с ветвями — 95.28%. Среда: Windows, Python 3.14.6, Playwright 1.65.3, Chromium 159.0.8154.6. Эти данные относятся к локальному запуску. Дополнительно подтверждён успешный [удалённый CI на Ubuntu / Python 3.12](https://github.com/onetaper-gleb/Judge-helper/actions/runs/48368116505); последующие запуски отображаются в Actions.

| ID | Проверяемое условие | Проверка и предел доказательства |
| --- | --- | --- |
| NFR-01 | Пароль не хранится и не возвращается открытым текстом | `tests/test_auth.py::test_password_stored_as_hash_and_never_returned`; криптографический аудит не проводился |
| NFR-02 | Изменяющие запросы без CSRF-токена отклоняются | `tests/test_auth.py::test_registration_rejects_missing_csrf`; все POST/PUT/PATCH/DELETE проверяет общий middleware |
| NFR-03 | Недостоверные сессии не дают доступа | `tests/test_auth.py::test_stale_session_cannot_authenticate`, `test_me_requires_authentication` |
| NFR-09 | ID за пределами SQLite INTEGER не вызывают ошибку сервера | `tests/test_competition.py::test_missing_participant_returns_404`: PATCH, DELETE и PUT с ID больше 2^63−1 дают 404 |
| NFR-04 | Строки пользователя не превращаются в PDF-разметку или HTML-код | `tests/test_reporting.py::test_pdf_escapes_markup_in_names_and_judge_email`; браузерные проверки `test_browser_*` дополняют API-проверки |
| NFR-05 | Основной поток работает в настоящем браузере; доступны подписи полей и клавиатурный ввод | `tests/test_browser.py::test_browser_complete_judging_and_pdf`, `test_browser_edit_delete_and_validation`, `test_browser_ranking_filters_and_notification_preferences`, `test_browser_mobile_keyboard_and_accessible_structure`, `test_browser_untrusted_text_is_inert_and_security_headers`, `test_browser_logout_login_and_restart_preserves_data`. Это ограниченная проверка, а не WCAG-сертификация |
| NFR-06 | Измеряется время работы списка результатов на фиксированном объёме | `scripts/benchmark.py`: 1000 участников, 40 запросов, 4 параллельных читателя; медиана 37.36 мс, p95 43.40 мс, максимум 45.85 мс при пороге p95 <2000 мс. Flask test client без сетевой задержки; значения не доказывают поддержку произвольной нагрузки |
| NFR-07 | Данные и оценки остаются в SQLite после окончания запроса | Интеграционные тесты используют разные запросы и проверяют БД; восстановление после потери диска требует отдельной политики резервного копирования |
| NFR-08 | Автотесты запускаются локально и в CI | workflow в `.github/workflows/`; публикация workflow и успешный удалённый запуск — отдельные наблюдаемые события |

## Неустранённая неопределённость исходного задания

«Справедливый балл» не определяет спортивный алгоритм: в проекте проверяются пределы, арифметика и прозрачность результата. «Официальный протокол» требует согласования формы с организатором. «Работать быстро», «много участников», «на всех телефонах» требуют численных SLA и перечня устройств. «Данные не должны теряться» требует условий резервирования, RPO и RTO. Бюджет 1 млн рублей и срок 3 месяца — ограничения исходного ТЗ, а не измеренные затраты или фактическая длительность разработки.
