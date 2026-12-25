# شرح شغل Member 5 بعد إضافة Gemini

فكرة المشروع: عندنا 4 Agents، كل واحد ليه role. أنا مسؤولة عن RecipeNormalizer وهو أول Agent، وبعده Researcher ثم Reviewer ثم Writer، وده Fixed Pipeline.

## الفرق بين النسخة الأولى والنسخة الجديدة

الأولى كانت Rule-Based خالص. النسخة الجديدة Hybrid: Gemini عنده System Prompt خاص بالـ Normalizer وبيستخدم Python Function Tool. نفس فكرة السكشن: LLM + Tools + History + Loop. لكن Python بيعمل Guardrails قبل الموديل وبعده علشان ما نخمنش كميات أو نغيّر مكونات.

## مثال بالترتيب

الوصفة فيها 0.25 kg rice و20 g soy sauce.
1. Preflight: الكود يتأكد إن الوصفة سليمة، والـ notes مش تعليمات. لو فيه مشكلة بيوقف من غير ما يبعت حاجة للموديل.
2. Model Request: Gemini بياخد البيانات المسموح بيها بالكميات الأصلية، ويطلب normalize_ingredients.
3. Tool Call: الكود يحول 0.25 kg لـ250 g ويتأكد إن الموديل ما حذفش أو غيّر المكونات.
4. Observation: نتيجة الـ Tool بترجع للموديل.
5. Final Response: Gemini يجمع البيانات في JSON.
6. Output Validation: Python يقارن الرد بالمصدر. لو غلط يقف. لو صحيح يبعت الـ normalized record بس للمرحلة التالية.

## Guardrails

- Validation: ماينفعش Gemini يقدّر كمية ناقصة أو يحذف مكوّن؛ الرد لازم يطابق المصدر.
- Budget: حد أقصى 4 model requests و2 tool calls للـ Normalizer. حد retry للـ lookup عند التيم هو واحد.
- Untrusted Text: الـ notes بتفضل خارج الموديل. بنستخرج فقط معلومات cross-contact المعروفة، والنصوص غير المفهومة أو المشبوهة بتوقف التنفيذ.

## Tests وTracing

33 اختبار قديم + 15 اختبار mock للـ Gemini + اختبار SDK transport = 49 اختبار محلي (اختبار الـ SDK يحتاج تثبيت المكتبة). الـ mock بيجرب المنطق بدون API، مش Gemini الحقيقي.
الـ Live Demo والـ Live Evaluation بيتشغلوا بمفتاح Gemini على الجهاز. الـ trace بيسجل model request وtool call وstatus وعداد المحاولات من غير مفتاح أو notes خام.
النسخة المدمجة موجودة الآن. نجحت الاختبارات المحلية باستخدام الاستجابات التجريبية للنموذج؛ التشغيل الفعلي الكامل باستخدام Gemini يحتاج المفتاح على جهازكم.

## أوامر التشغيل
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m scripts.gemini_evaluate --demo
python -m scripts.gemini_evaluate

مهم: الـ normalizer لا يقرر إن الطعام آمن بذاته. ده دور الـ Reviewer والـ validation gate في النظام النهائي.


## تشغيل النظام الكامل (النسخة المدمجة)

- الاختبارات المحلية: `python -m scripts.check_all`
- عرض حالتين مع Gemini الحقيقي: `python -m scripts.team_evaluate --demo`
- تقييم الست حالات: `python -m scripts.team_evaluate`
- الواجهة: `python server.py` ثم افتحي http://127.0.0.1:8000/ .
- وضع التجربة المحلي: أضيفي `--offline`، وهو لا يمثل اتصالًا حقيقيًا بالنموذج.
