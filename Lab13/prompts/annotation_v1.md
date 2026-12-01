# Підказка розмітника Б (kappa)

- Версія: `annotation_v1`
- Модель: `gemma4:e4b`, temperature=0, seed=42, format=json
- Завдання: для кожного з 30 тверджень вирішити, чи `evidence` підтверджує
  трійку `subject — relation — object`. Відповідь: `{"labels":[{"id":"A01","label":1}, ...]}`,
  де 1 — підтверджено, 0 — ні. Evidence є вирішальним; зовнішні знання не
  використовувати.
