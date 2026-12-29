# The 13 measurements the risk model uses

## Age (age) العمر
The patient's age in years. Allowed range: 1 to 120. Heart disease risk grows with age.
العمر بالسنوات، من 1 إلى 120. يزداد خطر أمراض القلب مع التقدم في العمر.

## Sex (sex) الجنس
1 = male, 0 = female. In the Cleveland data, men had heart disease more often than women.
1 = ذكر، 0 = أنثى.

## Chest pain type (chest_pain_type) نوع ألم الصدر
1 = typical angina: chest pain caused by effort and relieved by rest.
2 = atypical angina: chest pain that does not fully match typical angina.
3 = non-anginal pain: chest pain that is probably not from the heart.
4 = asymptomatic: no chest pain.
In this dataset, many patients with heart disease were asymptomatic (type 4), so no chest pain does not mean low risk.
نوع ألم الصدر: 1 ذبحة صدرية نموذجية، 2 ذبحة غير نموذجية، 3 ألم غير ذبحي، 4 بدون أعراض.

## Resting blood pressure (resting_blood_pressure) ضغط الدم أثناء الراحة
Systolic blood pressure in mm Hg, measured at rest on admission to hospital. Allowed range: 50 to 250.
A value of 140 or more is usually considered high blood pressure.
ضغط الدم الانقباضي أثناء الراحة بوحدة ملم زئبق.

## Cholesterol (cholesterol) الكوليسترول
Serum cholesterol in mg/dl. Allowed range: 100 to 600. Values of 240 or more are usually considered high.
الكوليسترول في الدم بوحدة ملغ/دسل. القيمة 240 فأكثر تعتبر مرتفعة عادة.

## Fasting blood sugar (fasting_blood_sugar) سكر الصيام
1 = fasting blood sugar above 120 mg/dl, 0 = 120 mg/dl or below. High fasting sugar can be a sign of diabetes.
سكر الصيام: 1 إذا كان أعلى من 120 ملغ/دسل، و 0 إذا كان 120 أو أقل.

## Resting ECG (resting_ecg) تخطيط القلب أثناء الراحة
0 = normal.
1 = ST-T wave abnormality.
2 = probable or definite left ventricular hypertrophy (a thick heart muscle wall).
تخطيط القلب: 0 طبيعي، 1 تغيرات في موجة ST-T، 2 تضخم البطين الأيسر.

## Maximum heart rate (max_heart_rate) أقصى نبض للقلب
The highest heart rate reached during the exercise test, in beats per minute. Allowed range: 50 to 250.
A lower maximum heart rate during exercise was linked with more heart disease in this data.
أقصى نبض وصل إليه القلب أثناء اختبار الجهد.

## Exercise-induced angina (exercise_angina) ذبحة مع الجهد
1 = chest pain appeared during the exercise test, 0 = no chest pain during exercise.
الذبحة الناتجة عن الجهد: 1 نعم، 0 لا.

## ST depression (st_depression) انخفاض مقطع ST
How much the ST segment of the ECG goes down during exercise compared with rest, in millimetres (oldpeak). Allowed range: 0 to 10.
A bigger value usually means the heart muscle gets less blood during effort.
مقدار انخفاض مقطع ST في تخطيط القلب أثناء الجهد مقارنة بالراحة.

## ST slope (st_slope) ميل مقطع ST
The slope of the peak exercise ST segment. 1 = upsloping, 2 = flat, 3 = downsloping.
Flat and downsloping slopes are more common in patients with heart disease.
ميل مقطع ST: 1 صاعد، 2 مستوٍ، 3 هابط.

## Major vessels (major_vessels) عدد الأوعية الرئيسية
The number of major blood vessels (0 to 3) colored by fluoroscopy. More colored vessels were linked with more heart disease in this data.
عدد الأوعية الدموية الرئيسية الظاهرة بالتنظير الفلوري، من 0 إلى 3.

## Thalassemia test (thalassemia) فحص الثلاسيميا
Result of the thallium stress test. 3 = normal, 6 = fixed defect, 7 = reversible defect.
فحص الثاليوم: 3 طبيعي، 6 عيب ثابت، 7 عيب قابل للانعكاس.
