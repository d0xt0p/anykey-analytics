# AnyKey Analytics 2.3.1 · контракт Publisher v3

[Полный пример ответа](docs/publisher-v3.example.json) создан из демонстрационных данных командой `python3 docs/example_v3.py`.

## Запрос и кэш

Один GET `/api/v3/publisher.json` каждые 15 минут. Используйте существующую авторизацию прокси по HTTPS. Встроенный веб-сервер слушает локальный порт без собственной авторизации. Закройте весь сайт и API авторизацией NPM. Не встраивайте пароли в адрес или логи.

Принимать HTTP 200 и JSON с version = 3, audience = readers, ожидаемым site, корректными окнами и целочисленным updated. До первого пересчёта возможен HTTP 503. Проверять время на клиенте при каждом чтении. Снимок устарел, если now > freshness.stale_after. Порог равен updated + 2 × interval_seconds + 120. updated и все границы скользящих окон указаны в секундах Unix. utc_offset_seconds нужен для подписей. first_available в freshness — нижняя граница доступных событий. shlink_index_updated может быть null.

Ключ кэша включает сайт, версию и аудиторию. Обновляйте весь снимок атомарно. При ошибке показывайте последнее валидное состояние v3 с временем и предупреждением. Если его нет, показывайте отсутствие данных. Не используйте прежний кэш без аудитории или корневые итоги v1/v2. При переходе между выпусками проверяйте version и audience, конкретная строка build нужна для диагностики.

## Периоды

periods содержит 24h, 7d и 30d. В каждом есть current, previous, comparable и change_pct. Пример чтения семидневных итогов на Python.

```python
window = data["periods"]["7d"]
current = window["current"]
views = current["totals"]["views"]
previous = window["previous"]["totals"]["views"]
percent = window["change_pct"]["views"]
```

Каждое окно полуоткрыто [start, end). Для current конец равен updated + 1. Длина окна в секундах равна числу суток × 86400. Предыдущее окно такой же длины заканчивается в начале текущего. При complete=false показывайте отметку о неполных данных. Как в интерфейсе, complete проверяет глубину доступной истории и не гарантирует отсутствие пропусков внутри периода. comparable требует полноты обеих частей. Проценты по четырём итогам, sessions и depth округлены до десятых. При нулевой базе или неполном сравнении значение null. Данные current и previous остаются доступными даже при неполном покрытии.

### Содержимое current и previous

| Поле | Смысл |
|---|---|
| totals.views, visitors, repeats, articles | Просмотры, оценка посетителей, повторные открытия, число разных статей. Повторы считаются по парам посетитель–статья |
| sessions, depth | Сессии с открытием статьи и среднее число просмотров в них |
| sources | Источники просмотров |
| entries, attributed_views | Входы и просмотры по источнику начала сессии с учётом навигации |
| articles[] | title, url, views, visitors, repeats. Сопоставляйте по url без меток |
| utm[] | url, source, medium, campaign, content, placement, views, visitors, sessions |
| campaigns[] | url, campaign, views, visitors, sessions. Ключ выпуска — пара URL и кампании |
| platforms[] | source, views, visitors, sessions по размеченным открытиям |
| placements | Число размеченных просмотров в каждой группе qr, link, other |

В этих массивах UTM учитывается запрос статьи с utm_source. Имена площадок нормализованы как в Analytics. Пустая campaign допустима. Параметр content равный qr или с окончанием _qr учитывается как qr, аналогично link и _link. Остальные значения дают other. Это тип метки, физическое сканирование кода не проверяется. Для разбивки отдельного выпуска отберите строки utm по url и campaign, группируйте views по source и placement. Для уникальных посетителей и сессий используйте готовые агрегаты соответствующего уровня. Один человек может встретиться в нескольких строках. Не складывайте уникальных, скользящие снимки или показатели Shlink с просмотрами.

## Диагностика, история и совместимость

- quality.window = 7d. categories содержит пары [запросы, сессии] для readers, suspect, robots и service. shlink_filter, shlink_matches и technical_counts служат для диагностики. Не вычитайте их повторно из readers.
- shlink имеет значение null или содержит scope = lifetime, updated и items с code, total, non_bots, title и url. Это статистика коротких ссылок за всё время.
- history.days содержит завершённые даты сайта. Порядок значений определён history.fields. Пропущенная дата означает отсутствие сведений. daily_visitors нельзя суммировать для оценки аудитории. history.periods["90"] и ["365"] содержат current и previous с датами start и end включительно, coverage в днях, views и общий change_pct на уровне пары. История не содержит UTM за произвольные даты.
- При одном updated значения periods["7d"].current.totals в порядке views, visitors, repeats, articles совпадают с rc3.readers.totals API v2 и обзором «Вероятные читатели». API v1 и корень v2 сохраняют подозрительные просмотры. Скрипт verify23.sh проверяет один снимок. Сравнение периодов не требует нескольких HTTP-запросов.
