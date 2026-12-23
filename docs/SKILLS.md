# المهارات

المهارة وحدة منطق نقية: تأخذ `dict` وتعيد `SkillResult`. لا شبكة، لا قاعدة بيانات، لا كتابة ملفات، ولا مفاتيح في المخرجات.

## العقد

```python
@dataclass(frozen=True)
class SkillResult:
    ok: bool
    output: str
    data: dict

class Skill(Protocol):
    name: str
    description: str
    def run(self, payload: dict) -> SkillResult: ...
```

المدخل الناقص يرفع `SkillInputError`، والخادم يحوّله إلى `400`. أي استثناء آخر يصل إلى `500` عام.

## المهارات المضمّنة

| الاسم | المدخل | المخرج |
|---|---|---|
| `code_review` | `{"code": "..."}` | ملاحظات بأسطر: `eval`/`exec`, `shell=True`, `except` عارية, علامات مؤجلة, أسرار محجوبة |
| `secret_scan` | `{"text": "..."}` | أسطر فيها النوع والموضع وقيمة محجوبة |
| `summarize` | `{"text": "...", "max_sentences": 3}` | ملخص استخلاصي يحافظ على ترتيب الجمل |

## إضافة مهارة

1. أنشئ ملفًا في `src/si_mind/skills/` يحوي صنفًا فيه `name` و`description` و`run`.
2. استخدم `require_text` أو تحققك الخاص، وارفع `SkillInputError` عند نقص المدخل.
3. لا تُعد أي سر كما هو؛ استخدم `si_mind.secrets.redact`.
4. أضف الصنف إلى `BUILTIN` في `skills/__init__.py`.
5. أضف اختبارًا في `tests/test_skills.py`: حالة نجاح، حالة مدخل ناقص، وتأكد أن أي سر لا يظهر في `output`.

المهارة تصبح متاحة فورًا عبر `GET /api/skills` و`POST /api/skills/{name}`. لا حاجة لتعديل الخادم.

## قواعد التصميم

- الحتمية أولًا: نفس المدخل يعطي نفس المخرج، بلا وقت ولا عشوائية.
- المخرجات نصية قصيرة قابلة للعرض، والتفاصيل في `data`.
- لا تُخفِ الملاحظة لصالح جمال النص. `code_review` يقول ما وجد ولو كان قليلًا.
- المهارة التي تحتاج نموذجًا تُبنى كطبقة فوق `providers` خارج السجل النقي، حتى يبقى السجل قابلًا للاختبار بلا شبكة.
