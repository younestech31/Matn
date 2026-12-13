import csv,json,pathlib
root=pathlib.Path('/home/user/matn-comparison'); ref=root/'reference'
fields=[
('F01','contractTypeId','جزئي','كتالوج sale_real_estate/rent_residential/debt_ack/commercial_lease/blank_draft؛ لا فروع استقبال أو شركة/فريضة','G01'),
('F02','—','غير موجود','لا receivedAt أو Dossier؛ وقت المراجعة ليس تاريخ الاستقبال','G01'),
('F03','date','جزئي','حقل date في البيع؛ لا فصل رسمي بين تاريخ العقد والتوقيع والفهرسة','G02'),
('F04','—','غير موجود','لا موعد توقيع مستقل؛ stateLog ليس موعدًا','G02'),
('F05','ref / reference','جزئي','مرجع مستند حر لا دفتر فهرس أو فريدية مكتب/سنة','G11'),
('F06','seller / owner / debtor / partyRoles','جزئي','أسماء حقول ودور؛ registry party محلي، ليس مصدر هوية موثقًا','G09'),
('F07','buyer / tenant / lender / partyRoles','جزئي','حقل/دور؛ هوية مستقلة تحتاج ربطًا وتنظيمًا','G09'),
('F08','price / rent / total','جزئي','قيمة decimal داخل المسودة؛ لا حقيقة مشتركة أو فهرس','G07'),
('F09','—','غير موجود','لا pages/copy في فهرس؛ عدد فقرات DOCX ليس صفحات مخرجات','G11'),
('F10','assess.ready / VALIDATED','جزئي','جاهزية الحقول؛ لا تكامل ملف/مرفقات أو بوابة انتقال','G02'),
('F11','city','جزئي','نص مدينة؛ لا محافظة/ولاية مرجعية أو ربط جهة','G01'),
('F12','—','غير موجود','لا wadi3a أو نسبة/مبلغ وديعة؛ tariffNote نص فقط','G11'),
('F13','—','غير موجود','لا حساب رسوم/خمس؛ TAX_SITUATION عنوان/دور فقط','G07'),
('F14','sections[].text / C.source','موجود','نص مهيكل وبنود؛ لا نسخة من محرر المرجع','G03'),
('F15','clauseCode / sectionRules / conditionExpr','جزئي','كتالوج وشروط؛ فقد هوية في source وغياب شرط صامت','G03'),
('F16','fields[] / {{key}} / C.reconcile','موجود','مفتاح ثابت وقيم موحدة؛ تباينات C.reconcile لا تختار بصمت','G07'),
('F17','person/text/date/money/area/number/duration/code','جزئي','8 أنواع؛ لا number1letter أو achkas أو chahid أو person_moral كأنواع مستقلة','G09'),
('F18','—','غير موجود','لا office profile؛ الثابت مستخدم المكتب ليس هوية','G08'),
('F19','—','غير موجود','لا دفع/شيك/مستفيد في نواة المحرر أو SQLite','G11'),
('F20','—','غير موجود','لا سجل أصل ملكية/تاريخ اقتناء؛ address نص فقط','G09'),
('F21','address / purpose','جزئي','عنوان العقار ونص الغرض؛ لا سجل عقار مستقل','G09'),
('F22','partyRoles / person','جزئي','سجل أطراف/لقطات؛ هوية بائع/مشتري ليست مطابقة لحقول المرجع','G09'),
('F23','price','جزئي','قيمة البيع فقط؛ لا khoms_value أو سعر اقتناء','G07'),
('F24','—','غير موجود','لا fiscal_par1..5 أو محرك جبائي','G11'),
('F25','today / generatedAt / time','جزئي','تاريخ وقت النظام للمراجعة/الإخراج؛ لا رمز today_date مع سياسة توليد موثقة','G07'),
('F26','REGISTERED / PUBLISHED / stateLog','جزئي','حالات فقط؛ لا مرجع جهة/تاريخ/رسوم تسجيل أو شهر','G11'),
('F27','docStyle / masterStyle / referenceDoc','جزئي','وراثة تنسيق؛ لا فحص قالب جهة/إصدار مخرج مستقل','G03'),
('F28','contractTypeId / templateId / familyId / version','جزئي','قوالب محلية/محمولة؛ لا تطابق مع نموذج المرجع','G03'),
('F29','—','غير موجود','لا attachments أو رفع مرفقات من استقبال؛ لا نسخ مرفقات فعلية','G11'),
('F30','SIGNED / stateLog / events','جزئي','تغيير حالة يدوي لا توقيع/دليل؛ events إخراج لا تسليم','G02'),
('F31','rev / sha256 / prevHash / command_receipt','جزئي','مراجعات/إيصالات وpin موجودة؛ لا signed snapshot كامل أو event log عام','G02'),
]
raw=json.loads((ref/'evidence/field_dictionary.json').read_text()); fs={x['id']:x for x in raw['fields']}
rows=[{'id':id,'reference_field':fs[id]['name'],'reference_names':fs[id]['observed_names'],'matn_mapping':m,'status':s,'note':n,'gap':g,'reference_evidence':' / '.join(fs[id]['evidence'])} for id,m,s,n,g in fields]
(root/'field-mapping.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
with (root/'field-mapping.csv').open('w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
raw=json.loads((ref/'evidence/output_inventory.json').read_text()); outputs=json.loads((root/'output-mapping.json').read_text()); by={o['id']:o for o in outputs}
by['O38']['note']='لا معاينة حساب فهرس أو محرك رسوم؛ tariffClass/deadlines بيانات وصفية لا حساب. O38 وحده في المرجع استجابة فعلية للرسوم.'
by['O07']['note']='عنوان/دور LAND_REG_EXTRACT؛ لا إرسال أو تأكيد جهة أو تسجيل فعلية.'
by['O08']['note']='عنوان/دور TAX_SITUATION؛ لا حساب جبائي أو فقرات fiscal_par1..5.'
by['O37']['note']='النسخ الاحتياطي المحلي JSON/اختياري التشفير؛ أثر المتصفح metadata فقط ولا يطابق تعريف نسخة احتياطية مقروءة للنظام.'
(root/'output-mapping.json').write_text(json.dumps(outputs,ensure_ascii=False,indent=2)+'\n')
with (root/'output-mapping.csv').open('w',encoding='utf-8',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(outputs[0])); w.writeheader(); w.writerows(outputs)
print(len(rows),len(outputs))
