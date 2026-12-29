## Статистика читателей для Publisher

- GET `/api/v3/publisher.json` возвращает один снимок с текущими и предыдущими окнами за сутки, 7 и 30 дней. Доступны статьи, источники, UTM, кампании, площадки, разбивка QR и ссылок, история и срок актуальности.
- Включена тема AnyKey UI 1.0. Установщик сохраняет локальный шаблон с маркером AnyKey UI 1.0 при обновлении с 2.3.0.
- Поддержка v1 и v2 сохранена. Для перехода на читательские итоги отдельно обновите коннектор Publisher по [контракту](https://github.com/d0xt0p/anykey-analytics/blob/v2.3.1/API-v3.md).

## Обновление

Загрузите ZIP и SHA256SUMS из релиза в отдельную папку, сохраните локальные изменения compose.yaml, nginx.conf и report. Резервная копия кода не содержит тома Docker.

```bash
sha256sum -c SHA256SUMS &&
python3 -m zipfile -e AnyKey-Analytics-2.3.1.zip . &&
cd anykey-analytics-2.3.1 &&
bash install.sh /apps/anykey-analytics
```

Сохраните команду Rollback из вывода. При первой установке настройте .env по README и запустите bash start.sh.
