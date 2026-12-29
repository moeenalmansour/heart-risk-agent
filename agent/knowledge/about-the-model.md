# About the heart risk model and how to use its result

## What the model is (model, logistic regression) عن النموذج
The risk score comes from our Part 1 model: a Logistic Regression trained with scikit-learn on the UCI Heart Disease Cleveland dataset (303 patients from the Cleveland Clinic, collected in 1988).
It returns a probability between 0 and 1. A probability of 0.5 or more is labelled high risk.
The model passed our promotion gate: ROC-AUC at least 0.85, F1 at least 0.75 and recall at least 0.75 on test data.
النموذج انحدار لوجستي تم تدريبه على بيانات كليفلاند لأمراض القلب (303 مرضى).

## Limits of the model (limitations, accuracy) حدود النموذج
The dataset is small and old, and most patients were men from one hospital in the United States. Results may be less accurate for other groups, for example patients in Jordan.
The model is a screening aid. It does not replace a doctor, a full examination or tests such as an angiogram.
البيانات قليلة وقديمة، والنتيجة أداة مساعدة فقط ولا تغني عن الطبيب.

## What to do with a high risk result (high risk, next steps) ماذا أفعل إذا كانت النتيجة خطر مرتفع
A high risk result means the patient should be checked by a cardiologist soon. The doctor decides which tests are needed.
Anyone with chest pain at rest, pain that spreads to the arm or jaw, shortness of breath or fainting should get emergency care right away.
النتيجة المرتفعة تعني أن المريض يحتاج مراجعة طبيب قلب. ألم الصدر الشديد أو ضيق التنفس يحتاج طوارئ فوراً.

## What to do with a low risk result (low risk) النتيجة منخفضة
A low risk result does not rule out heart disease. If the patient has symptoms, a doctor should still check them.
النتيجة المنخفضة لا تنفي وجود مرض القلب.

## Common heart risk factors (risk factors, prevention) عوامل الخطر
Common risk factors include high blood pressure, high cholesterol, diabetes, smoking, obesity, lack of exercise, older age and a family history of heart disease.
Not smoking, regular exercise, a healthy diet and controlling blood pressure, sugar and cholesterol lower the risk.
عوامل الخطر: ارتفاع الضغط، ارتفاع الكوليسترول، السكري، التدخين، السمنة، قلة الحركة، العمر، والتاريخ العائلي.

## Privacy (privacy, data) الخصوصية
Do not send patient names, phone numbers, emails or national ID numbers. The assistant removes them automatically before the language model sees the message.
The language model runs inside our own cluster, so patient data does not leave it.
لا ترسل اسم المريض أو رقمه الوطني أو هاتفه. يتم حذفها تلقائياً.
