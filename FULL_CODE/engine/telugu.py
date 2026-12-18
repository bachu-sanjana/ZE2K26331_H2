"""Curated medical Telugu (te) translator preserving Latin drug names, doses, and dates."""

from __future__ import annotations

import re
from datetime import date
from typing import Dict, List

from .parser import ParsedMedicine, ParsedSummary

TE_WEEKDAYS = ["సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"]
TE_MONTHS = [
    "జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్",
    "జూలై", "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్",
]

# Curated plain-language Telugu explanations for all 81 drugs in drug_reference.csv
DRUG_PURPOSE_TE: Dict[str, str] = {
    "aceclofenac": "నొప్పి మరియు వాపును తగ్గించే మందు",
    "acenocoumarol": "రక్తం గడ్డకట్టకుండా పల్చగా చేసే మందు (దీనికి క్రమం తప్పకుండా INR రక్త పరీక్ష అవసరం)",
    "amlodipine": "రక్తపోటు (BP) తగ్గించే మందు",
    "amoxicillin + clavulanic acid": "ఇన్ఫెక్షన్ కలిగించే క్రిములను నాశనం చేసే యాంటీబయాటిక్ మందు",
    "apixaban": "రక్తం గడ్డకట్టకుండా మరియు పక్షవాతం రాకుండా కాపాడే మందు",
    "aspirin": "రక్తం గడ్డకట్టకుండా పల్చగా ఉంచే మందు",
    "atorvastatin": "కొలెస్ట్రాల్ తగ్గించి గుండె మరియు రక్తనాళాలను రక్షించే మందు",
    "azithromycin": "ఇన్ఫెక్షన్ క్రిములను చంపే యాంటీబయాటిక్ మందు",
    "bisoprolol": "గుండె వేగాన్ని తగ్గించి గుండెను రక్షించే మందు",
    "budesonide + formoterol": "శ్వాస నాళాలను రోజూ తెరిచి ప్రశాంతంగా ఉంచే నియంత్రణ ఇన్హేలర్",
    "calcium carbonate + vitamin d3": "ఎముకల బలానికి కాల్షియం మరియు విటమిన్ D3 మందు",
    "carvedilol": "గుండె వేగాన్ని నియంత్రించి బలహీనమైన గుండెకు సాయపడే మందు",
    "cefixime": "ఇన్ఫెక్షన్ క్రిములను తగ్గించే యాంటీబయాటిక్ మందు",
    "cefuroxime": "ఇన్ఫెక్షన్ క్రిములను నాశనం చేసే యాంటీబయాటిక్ మందు",
    "cholecalciferol": "ఎముకలు దృఢంగా ఉండటానికి విటమిన్ D3 మందు",
    "clopidogrel": "రక్తం గడ్డకట్టకుండా నిరోధించే మందు",
    "dabigatran": "రక్తం గడ్డకట్టకుండా మరియు పక్షవాతం రాకుండా రక్షించే మందు",
    "dapagliflozin": "గుండె మరియు మూత్రపిండాలకు సాయపడే మందు; మధుమేహంలో రక్తంలో చక్కెరను కూడా తగ్గిస్తుంది",
    "diclofenac": "నొప్పి మరియు వాపు తగ్గించే మందు",
    "digoxin": "వేగంగా మరియు క్రమరహితంగా కొట్టుకునే గుండె లయను నియంత్రించే మందు",
    "diltiazem": "వేగమైన గుండె చప్పుడును తగ్గించే మందు",
    "doxycycline": "ఇన్ఫెక్షన్ క్రిములను నయం చేసే యాంటీబయాటిక్ మందు",
    "empagliflozin": "గుండె మరియు మూత్రపిండాలకు సాయపడే మందు; మధుమేహంలో చక్కెర స్థాయిని కూడా తగ్గిస్తుంది",
    "enalapril": "రక్తపోటు తగ్గించి గుండె మరియు మూత్రపిండాలను కాపాడే మందు",
    "enoxaparin": "కాళ్లలో రక్తం గడ్డకట్టకుండా నిరోధించే ఇంజెక్షన్",
    "etoricoxib": "నొప్పి మరియు వాపు తగ్గించే మందు",
    "ferrous sulphate + folic acid": "రక్తహీనత తగ్గించి రక్తం (హీమోగ్లోబిన్) పెంచే ఐరన్ మరియు ఫోలిక్ యాసిడ్ మాత్ర",
    "furosemide": "శరీరంలో అదనపు నీటిని మూత్రం ద్వారా బయటకు పంపే మందు",
    "glimepiride": "రక్తంలో చక్కెర స్థాయిని తగ్గించే మందు",
    "ibuprofen": "నొప్పి మరియు వాపు తగ్గించే మందు",
    "insulin aspart": "భోజనం తర్వాత పెరిగే చక్కెరను త్వరగా నియంత్రించే ఇన్సులిన్",
    "insulin glargine": "రోజంతా మరియు రాత్రంతా రక్తంలో చక్కెరను స్థిరంగా ఉంచే దీర్ఘకాలిక ఇన్సులిన్",
    "insulin premix 30/70": "ఉదయం మరియు రాత్రి భోజనానికి ముందు తీసుకునే మిశ్రమ ఇన్సులిన్",
    "insulin regular": "భోజనం తర్వాత పెరిగే చక్కెరను నియంత్రించే ఇన్సులిన్",
    "isoniazid + rifampicin + pyrazinamide + ethambutol": "టీబీ క్రిములను పూర్తిగా నయం చేసే 4 మందుల కలయిక మాత్ర (కోర్సు మొత్తం తప్పక పూర్తి చేయాలి)",
    "isosorbide dinitrate": "ఛాతీ నొప్పి వచ్చినప్పుడు వెంటనే ఉపశమనం కోసం నాలుక కింద పెట్టుకునే మాత్ర",
    "labetalol": "రక్తపోటు (BP) తగ్గించే మందు",
    "lactulose": "మలబద్ధకం రాకుండా మలాన్ని మృదువుగా చేసే సిరప్",
    "levofloxacin": "ఇన్ఫెక్షన్ క్రిములను నయం చేసే యాంటీబయాటిక్ మందు",
    "levothyroxine": "థైరాయిడ్ హార్మోన్ లోపాన్ని సరిచేసే మందు",
    "linagliptin": "రక్తంలో చక్కెరను నియంత్రణలో ఉంచే మందు",
    "losartan": "రక్తపోటు (BP) తగ్గించే మందు",
    "metformin": "రక్తంలో చక్కెర స్థాయిని నియంత్రణలో ఉంచే మందు",
    "metoprolol succinate": "గుండె వేగాన్ని తగ్గించి గుండెను రక్షించే మందు",
    "metronidazole": "కడుపు మరియు ప్రేగుల ఇన్ఫెక్షన్ తగ్గించే మందు",
    "montelukast": "ఆస్తమా దాడులను నివారించడానికి సాయపడే మందు",
    "mupirocin": "గాయంపై ఇన్ఫెక్షన్ రాకుండా రాసే యాంటీబయాటిక్ ఆయింట్‌మెంట్",
    "nifedipine": "రక్తపోటు (BP) తగ్గించే మందు",
    "nitroglycerin": "ఛాతీ నొప్పి వచ్చినప్పుడు వెంటనే ఉపశమనం కోసం నాలుక కింద పెట్టుకునే మాత్ర",
    "ondansetron": "వికారం మరియు వాంతులను ఆపే మందు",
    "ors (oral rehydration salts)": "జ్వరం, వాంతులు లేదా నీళ్ల విరేచనాల వల్ల కోల్పోయిన నీరు మరియు లవణాలను భర్తీ చేసే ORS ద్రావణం",
    "pantoprazole": "కడుపులో ఆమ్లాన్ని (యాసిడ్) తగ్గించి కడుపును రక్షించే మందు",
    "paracetamol": "జ్వరం మరియు నొప్పిని తగ్గించే మందు",
    "prasugrel": "రక్తం గడ్డకట్టకుండా పల్చగా ఉంచే మందు",
    "prednisolone": "శ్వాస నాళాలు లేదా శరీరంలో వాపును తగ్గించే స్టెరాయిడ్ మందు",
    "propranolol": "గుండె వేగాన్ని మరియు రక్తపోటును నియంత్రించే మందు",
    "pyridoxine": "టీబీ మందుల వల్ల నరాలకు వచ్చే దుష్ప్రభావాలను నివారించే విటమిన్ B6 మాత్ర",
    "rabeprazole": "కడుపులో యాసిడ్ తగ్గించి కడుపును రక్షించే మందు",
    "ramipril": "రక్తపోటు తగ్గించి గుండె మరియు మూత్రపిండాలను రక్షించే మందు",
    "rivaroxaban": "రక్తం గడ్డకట్టకుండా కాపాడే మందు",
    "rosuvastatin": "కొలెస్ట్రాల్ తగ్గించి గుండె మరియు రక్తనాళాలను రక్షించే మందు",
    "sacubitril + valsartan": "బలహీనమైన గుండె బాగా పనిచేయడానికి మరియు రక్తపోటు తగ్గడానికి సాయపడే మందు",
    "salbutamol": "శ్వాస ఆడనప్పుడు త్వరగా శ్వాస నాళాలను తెరిచే రిలీవర్ ఇన్హేలర్",
    "sitagliptin": "రక్తంలో చక్కెర స్థాయిని నియంత్రించే మందు",
    "spironolactone": "బలహీనమైన గుండెకు సాయపడి అదనపు నీటిని బయటకు పంపే మందు",
    "tamsulosin": "ప్రోస్టేట్ గ్రంథి సమస్యలో మూత్ర విసర్జన సులభం చేసే మందు",
    "telmisartan": "రక్తపోటు (BP) తగ్గించే మందు",
    "ticagrelor": "రక్తం గడ్డకట్టకుండా పల్చగా ఉంచే మందు",
    "timolol": "కంటి లోపలి ఒత్తిడిని (గ్లాకోమా) తగ్గించే కంటి చుక్కల మందు",
    "tiotropium": "శ్వాస నాళాలను రోజంతా తెరిచి ఉంచే ఇన్హేలర్ క్యాప్సూల్",
    "torsemide": "శరీరంలోని అదనపు నీటిని మూత్రం ద్వారా తగ్గించే మందు",
    "tramadol": "తీవ్రమైన నొప్పి ఉన్నప్పుడు మాత్రమే తీసుకునే బలమైన నొప్పి నివారిణి",
    "vildagliptin": "రక్తంలో చక్కెరను నియంత్రించే మందు",
}

TIMING_TE: Dict[str, str] = {
    "empty_stomach": "ఉదయం పరగడుపున",
    "before_breakfast": "ఉదయం అల్పాహారానికి 30 నిమిషాల ముందు",
    "before_bf_dinner_30": "ఉదయం అల్పాహారం మరియు రాత్రి భోజనానికి 30 నిమిషాల ముందు",
    "before_meals_30": "ప్రతి భోజనానికి 30 నిమిషాల ముందు",
    "before_meals_15": "ప్రతి భోజనానికి 15 నిమిషాల ముందు",
    "after_breakfast": "ఉదయం అల్పాహారం తర్వాత",
    "after_lunch": "మధ్యాహ్న భోజనం తర్వాత",
    "after_dinner": "రాత్రి భోజనం తర్వాత",
    "with_evening_meal": "రాత్రి భోజనంతో పాటు",
    "after_food": "భోజనం తర్వాత",
    "before_food": "భోజనానికి ముందు",
    "at_10pm": "ప్రతి రాత్రి 10 గంటలకు",
    "at_bedtime": "రాత్రి పడుకునే ముందు",
    "at_night": "రాత్రి సమయంలో",
    "in_the_morning": "ఉదయం సమయంలో",
}

# Curated Telugu translations for common clinical advice and warning sentences
PHRASE_MAP_TE: List[tuple[str, str]] = [
    (r"high temperature above 100\.4 F|fever.*100\.4", "100.4 F (38 C) కంటే ఎక్కువ జ్వరం రావడం"),
    # Specific multi-clause warning signs (ordered before shorter patterns)
    (r"chest pain.*(?:3.*under-the-tongue|3 sl|5 min(?:utes)? apart)", "నాలుక కింద 3 మాత్రలు (5 నిమిషాల తేడాతో) వేసుకున్న తర్వాత కూడా ఛాతీ నొప్పి తగ్గకపోవడం"),
    (r"chest pain.*heaviness.*sweating|chest pain, heaviness", "ఛాతీ నొప్పి, ఛాతీలో బరువుగా ఉండటం లేదా విపరీతంగా చెమటలు పట్టడం"),
    (r"cannot speak full sentences|unable to speak full sentences|too breathless to complete sentences", "ఊపిరి ఆడక పూర్తి వాక్యాలు కూడా మాట్లాడలేకపోవడం"),
    (r"(?:wheeze|wheezing|breathlessness).*not (?:relieved|eased|settling).*reliever inhaler", "రిలీవర్ ఇన్హేలర్ వాడిన తర్వాత కూడా ఆయాసం లేదా గురక తగ్గకపోవడం"),
    (r"high (?:temperature|grade fever).*100\.4|high fever with chills|high grade fever with chills", "100.4 F (38 C) కంటే ఎక్కువ జ్వరం లేదా చలితో కూడిన తీవ్రమైన జ్వరం రావడం"),
    (r"recurrence of fever|fever recurring.*3 days", "జ్వరం మళ్లీ రావడం లేదా ఆసుపత్రి నుండి వచ్చిన 3 రోజుల తర్వాత కూడా జ్వరం తగ్గకపోవడం"),
    (r"redness, swelling, pus|wound site redness", "గాయం దగ్గర ఎరుపు, వాపు, చీము లేదా ద్రవం కారడం"),
    (r"bleeding from (?:the )?wound|soakage of dressing", "గాయం నుండి రక్తం రావడం లేదా కట్టు రక్తంతో తడవడం"),
    (r"(?:bad|strong|severe) headache.*blurr", "తీవ్రమైన తలనొప్పి, కంటి చూపు మసకబారడం లేదా పొట్ట పైభాగంలో నొప్పి"),
    (r"blurr(?:ed|ing) (?:of )?vision.*colou?rs", "కంటి చూపు మసకబారడం లేదా రంగులను గుర్తించడంలో ఇబ్బంది కలగడం"),
    (r"fits or shaking spells|convulsions", "మూర్ఛలు లేదా వణుకు రావడం"),
    (r"bp 150/100|blood pressure 150/100|home bp >= 150/100|home blood pressure >= 150/100", "ఇంట్లో రక్తపోటు 150/100 mmHg లేదా అంతకంటే ఎక్కువగా నమోదవడం"),
    (r"vaginal bleeding|heavy bleeding.*pad|passing clots", "యోని నుండి అధిక రక్తస్రావం (గంటలో 1 ప్యాడ్ కంటే ఎక్కువ తడవడం) లేదా రక్తపు గడ్డలు రావడం"),
    (r"foul[- ]smelling.*(?:lochia|vaginal discharge)", "యోని నుండి దుర్వాసనతో కూడిన స్రావం రావడం"),
    (r"baby not drinking milk|baby.*poor feeding|baby not feeding well", "శిశువు సరిగా పాలు తాగకపోవడం, బాగా నిస్సత్తువగా ఉండటం, జ్వరం లేదా చర్మం పచ్చబడటం"),
    (r"ongoing sadness|feeling hopeless|feeling low or hopeless|harming your?self", "ఎక్కువ సమయం తీవ్రమైన దిగులు లేదా నిరాశగా ఉండటం, నిద్ర పట్టకపోవడం, లేదా మీకు లేదా శిశువుకు హాని కలిగించే ఆలోచనలు రావడం"),
    (r"unusual bleeding|bleeding from anywhere|gums,.*stools,.*vomiting blood", "చిగుళ్ళ నుండి, మూత్రంలో, నల్లని లేదా ఎర్రని మలంలో, లేదా వాంతిలో రక్తం కనిపించడం"),
    (r"heart beating very fast|palpitations", "గుండె వేగంగా లేదా క్రమం తప్పి కొట్టుకోవడం"),
    (r"feeling dizzy, fainting|dizziness, fainting|giddiness", "కళ్లు తిరగడం, మూర్ఛపోవడం లేదా స్పృహ కోల్పోవడం"),
    (r"calf.*swelling.*leg|leg vein blood clot|swelling of the leg", "కాలు పిక్కలో నొప్పి లేదా కాలు వాపు రావడం (రక్తనాళంలో గడ్డ కట్టే ప్రమాదం ఉండవచ్చు)"),
    (r"increasing pedal oedema|swelling of feet", "పాదాలు లేదా కాళ్లలో వాపు క్రమంగా పెరగడం"),
    (r"repeated vomiting|persistent vomiting|unable to take (?:food|orally)", "ఆగకుండా వాంతులు కావడం లేదా ఆహారం, నీరు తీసుకోలేకపోవడం"),
    (r"vomiting.*pain abdomen.*breathing|vomiting, pain in abdomen", "వాంతులు, కడుపు నొప్పి, వేగంగా శ్వాస తీసుకోవడం లేదా తీవ్రమైన మగత"),
    (r"swollen belly.*stool|abdominal distension|distension of abdomen", "కడుపు ఉబ్బిపోయి మలం లేదా గాలి బయటకు రాకపోవడం"),
    (r"strong or worsening pain in the belly|severe or increasing pain in abdomen|increasing abdominal pain", "కడుపు నొప్పి తీవ్రంగా ఉండటం లేదా పెరుగుతూ పోవడం"),
    (r"lips or fingers turning bluish|bluish lips", "పెదవులు లేదా వేలికొనలు నీలంగా మారడం, బాగా మగతగా లేదా గందరగోళంగా ఉండటం"),
    (r"signs of low sugar|low sugar symptoms|hypoglycaemia|sweating, shakiness, confusion", "చక్కెర తగ్గిన లక్షణాలు (చెమటలు, వణుకు, అయోమయం): వెంటనే 3 చెంచాల గ్లూకోజ్ లేదా చక్కెర నీటిలో కలిపి తాగి ఆసుపత్రికి రండి; మగతగా ఉంటే నోటి ద్వారా ఏమీ ఇవ్వకండి"),
    (r"blood sugar (?:above|higher than) 300|sugar > 300", "రెండు సార్లు పరీక్షించినప్పుడు రక్తంలో చక్కెర 300 mg/dl కంటే ఎక్కువగా రావడం"),
    (r"wt gain > 2 kg|weight gain", "3 రోజుల్లో బరువు 2 kg కంటే ఎక్కువ పెరగడం"),
    (r"urine output markedly reduced|marked decrease in urine output", "మూత్రం చాలా తక్కువగా రావడం"),
    (r"burning micturition|burning or pain while passing urine", "మూత్ర విసర్జన సమయంలో మంట లేదా నొప్పి కలగడం"),
    (r"inability to pass urine|unable to pass urine", "మూత్రం పూర్తిగా ఆగిపోవడం"),
    (r"scrotal swelling|pain in the scrotum", "వృషణాల వద్ద వాపు లేదా తీవ్రమైన నొప్పి రావడం"),
    (r"breast.*painful.*red|painful, red, hard swelling of the breast", "రొమ్ములో ఎర్రగా, గట్టిగా, నొప్పిగా వాపుతో పాటు జ్వరం రావడం"),
    (r"sudden weakness of face|slurr(?:ed|ing) of speech", "ముఖం, చేయి లేదా కాలులో అకస్మాత్తుగా బలహీనత రావడం లేదా మాట తడబడటం"),
    (r"coughing (?:up|out) blood|haemoptysis", "దగ్గులో రక్తం పడటం"),
    (r"increase in sputum|increased sputum|yellow or green", "కఫం ఎక్కువ కావడం లేదా పసుపు/ఆకుపచ్చ రంగులోకి మారడం"),
    (r"yellow(?:ish)? (?:discolouration of )?eyes or urine|jaundice", "కళ్లు లేదా మూత్రం పచ్చగా మారడం (కామెర్లు)"),
    (r"skin rash or itching", "శరీరమంతా దద్దుర్లు లేదా దురద రావడం"),
    (r"operated hand.*numbness|numbness.*operated hand", "శస్త్రచికిత్స చేసిన చేతిలో తిమ్మిరి, జలదరింపు, నీలం రంగు లేదా తీవ్రమైన వాపు రావడం"),
    (r"operated leg.*numbness|numbness.*operated leg", "శస్త్రచికిత్స చేసిన కాలులో తిమ్మిరి, జలదరింపు, నీలం రంగు లేదా తీవ్రమైన వాపు రావడం"),
    (r"trouble breathing|shortness of breath|short of breath|breathlessness", "శ్వాస ఆడకపోవడం లేదా ఊపిరి తీసుకోవడంలో ఇబ్బంది"),
    # Diet
    (r"diabetic food|diabetic diet|dm diet|avoid sugar, sweets, jaggery", "మధుమేహ ఆహారం: చక్కెర, మిఠాయిలు, బెల్లం, తేనె మరియు పండ్ల రసాలు తీసుకోవద్దు"),
    (r"avoid sugar and sweets|no sugar or sweets", "చక్కెర మరియు మిఠాయిలు మానండి; ఆరోగ్యకరమైన బరువును కాపాడుకోండి"),
    (r"eat small meals often|small,? frequent meals", "ఒకేసారి ఎక్కువ కాకుండా కొద్దికొద్దిగా తరచుగా భోజనం చేయండి; ఏ పూటా భోజనం మానవద్దు"),
    (r"heart[- ]healthy (?:food|diet)", "గుండె ఆరోగ్యకరమైన ఆహారం: కూరగాయలు, తాజా పండ్లు, తృణధాన్యాలు తినండి; వేపుళ్లు మరియు ఎక్కువ నూనె మానండి"),
    (r"low[- ]fat diet", "తక్కువ కొవ్వు ఉన్న ఆహారం తీసుకోండి; వేపుళ్లు, నూనె పదార్థాలు, నెయ్యి మరియు ఎర్ర మాంసం మానండి"),
    (r"less salt|low-salt food|little salt|salt < 5 g|5 g of salt", "ఉప్పు తక్కువగా తీసుకోండి (రోజుకు 5 g కంటే తక్కువ): ఊరగాయలు, అప్పడాలు, ఉప్పు చిరుతిళ్లు తినవద్దు"),
    (r"healthy food with 1 extra meal|nutritious diet", "రోజూ బలవర్ధకమైన ఆహారంతో పాటు 1 అదనపు భోజనం తీసుకోండి: ఆకుకూరలు, పాలు, పప్పు తినండి మరియు నీరు బాగా తాగండి"),
    (r"soft, easily digestible diet", "మొదటి 1 వారం తేలికగా జీర్ణమయ్యే మెత్తని ఆహారం తీసుకోండి, తర్వాత సాధారణ ఆహారం తీసుకోవచ్చు"),
    (r"high-fibre diet|high fibre diet", "పీచుపదార్థం ఎక్కువగా ఉన్న ఆహారం మరియు మలబద్ధకం రాకుండా తగినంత నీరు తీసుకోండి"),
    (r"high[- ]protein diet", "గాయం త్వరగా మానడానికి పప్పులు, గుడ్లు, పాలు, పనీర్ వంటి ప్రోటీన్ ఆహారం ఎక్కువగా తీసుకోండి"),
    (r"normal home food|normal diet", "ఇంట్లో వండిన సాధారణ ఆహారాన్ని సౌకర్యవంతంగా తీసుకోండి"),
    (r"fluid restriction|total fluids max 1\.5|not more than 1\.5 l", "రోజుకు మొత్తం ద్రవాలు (నీరు, టీ, పాలు, పప్పు సహా) గరిష్టంగా 1.5 లీటర్ల లోపు మాత్రమే తీసుకోండి"),
    (r"drink 2 to 3 litres|oral fluids 2-3 l|adequate oral fluids", "రోజుకు 2 నుండి 3 లీటర్ల నీరు మరియు ద్రవాలు తాగండి"),
    # Activity, wound, and other advice
    (r"take enough rest.*6 weeks|adequate rest.*6 weeks", "తగినంత విశ్రాంతి తీసుకోండి; 6 వారాల వరకు తేలికపాటి ఇంటి పనులు మాత్రమే చేయండి"),
    (r"do not lift.*5 kg|avoid lifting.*5 kg|lifting weight > 5 kg", "బరువైన వస్తువులు (5 kg కంటే ఎక్కువ) ఎత్తవద్దు"),
    (r"walk around the house|early ambulation", "రోజులో అనేక సార్లు ఇంట్లో నెమ్మదిగా నడవండి"),
    (r"support the wound with a pillow|splint wound with pillow", "దగ్గినప్పుడు లేదా తుమ్మినప్పుడు గాయం వద్ద దిండుతో మృదువుగా ఆసరా ఉంచండి; మలవిసర్జన సమయంలో ముక్కవద్దు"),
    (r"keep the (?:surgical )?cut(?:\s+area)? clean and dry|keep wound site clean and dry", "గాయం లేదా కుట్లు ఉన్న భాగాన్ని శుభ్రంగా మరియు పొడిగా ఉంచండి"),
    (r"bathe after 48 hours|bath allowed after 48", "48 గంటల తర్వాత స్నానం చేయవచ్చు; తర్వాత శుభ్రమైన గుడ్డతో గాయాన్ని మెల్లగా అద్ది పొడిగా చేయండి"),
    (r"nothing \(oil|do not apply oil, turmeric", "గాయంపై నూనె, పసుపు లేదా పొడి వంటివి ఏవీ రాయవద్దు"),
    (r"do not remove the dressing", "కట్టును మీరే విప్పవద్దు; తదుపరి తనిఖీ సమయంలో ఆసుపత్రిలో మారుస్తారు"),
    (r"slab to be kept dry|keep the plaster slab dry", "ప్లాస్టర్ కట్టును పొడిగా ఉంచండి; దాని లోపల ఏమీ దూర్చవద్దు"),
    (r"perineal care|perineal hygiene", "మలమూత్ర విసర్జన తర్వాత శుభ్రమైన నీటితో కడుక్కోండి; ప్రతి 4 నుండి 6 గంటలకు ప్యాడ్ మార్చండి"),
    (r"sitz bath", "రోజుకు 2 సార్లు 1 వారం పాటు గోరువెచ్చని నీటిలో సిట్జ్ బాత్ (sitz bath) చేయండి"),
    (r"kegel", "ప్రతిరోజూ పెల్విక్ ఫ్లోర్ (Kegel) వ్యాయామాలు చేయండి"),
    (r"do not smoke|no smoking|stop smoking|avoid smoking", "పొగత్రాగడం లేదా ఏ రూపంలోనూ పొగాకు వాడటం పూర్తిగా మానేయండి"),
    (r"avoid alcohol|strictly no alcohol", "మద్యం పూర్తిగా మానేయండి"),
    (r"never stop your blood-thinning|antiplatelets.*not to be stopped|do not stop blood thinners", "గుండె డాక్టర్ సలహా లేకుండా రక్తం పల్చగా చేసే మందులను (చిన్న శస్త్రచికిత్స లేదా దంత చికిత్స కోసం కూడా) ఎప్పుడూ ఆపవద్దు"),
    (r"over-the-counter painkiller|avoid otc painkillers|painkillers from the chemist", "డాక్టర్ సలహా లేకుండా మందుల షాపు నుండి నేరుగా నొప్పి మాత్రలు కొని వేసుకోవద్దు"),
    (r"feed the baby only breast milk.*6 months|exclusive breast\s*feeding", "6 నెలల వరకు శిశువుకు కేవలం తల్లి పాలు మాత్రమే ఇవ్వండి; ఇతర ఆహారం లేదా నీరు ఇవ్వవద్దు"),
    (r"check (?:your )?blood pressure at home|home blood pressure monitoring", "ఇంట్లో రోజుకు 2 సార్లు BP పరీక్షించి ఒక చార్ట్‌లో రాసుకోండి"),
    (r"check (?:your )?weight every morning|daily morning weight", "ప్రతి రోజూ ఉదయం బరువు చూసుకొని నమోదు చేయండి"),
    (r"avoid driving|no driving", "సూచించిన కాలం వరకు వాహనాలు నడపవద్దు"),
    (r"resume (?:office|desk) work", "2 వారాల తర్వాత ఆఫీసు లేదా డెస్క్ పనులు తిరిగి ప్రారంభించవచ్చు"),
    (r"dust.*smoke.*cold air|avoid triggers", "దుమ్ము, పొగ మరియు చల్లని గాలికి దూరంగా ఉండండి"),
    (r"chulha|biomass", "కట్టెల పొయ్యి (చుల్హా) పొగ మరియు దుమ్ముకు దూరంగా ఉండండి"),
    (r"inhaler.*spacer|use with spacer", "నేర్పిన విధంగానే స్పేసర్ పరికరంతో ఇన్హేలర్ వాడండి"),
    (r"foot care|barefoot", "ప్రతిరోజూ పాదాలను పరిశీలించుకోండి; ఎప్పుడూ చెప్పులు వేసుకోండి, చెప్పులు లేకుండా నడవవద్దు"),
    (r"blood sugar 4 times a day|home blood sugar checking qid", "రోజుకు 4 సార్లు (భోజనానికి ముందు మరియు పడుకునే ముందు) రక్తంలో చక్కెర పరీక్షించి చార్ట్‌లో రాయండి"),
    (r"fasting and post-meal|twice weekly", "వారానికి రెండుసార్లు పరగడుపున మరియు భోజనం తర్వాత చక్కెర పరీక్షించి నమోదు చేయండి"),
    (r"rotate (?:injection )?sites|change the injection spot", "ప్రతిసారి ఇంజెక్షన్ వేసే స్థలాన్ని (పొట్ట లేదా తొడపై) మార్చండి; ఇన్సులిన్‌ను ఫ్రిజ్‌లో ఉంచండి, ఫ్రీజర్‌లో పెట్టవద్దు"),
    (r"carry (?:sugar or )?glucose", "ఎల్లప్పుడూ మీ దగ్గర చక్కెర లేదా గ్లూకోజ్ ఉంచుకోండి"),
    (r"do not stop insulin|never stop insulin", "జబ్బు చేసినప్పుడు కూడా ఇన్సులిన్ ఆపవద్దు; ప్రతి 4 గంటలకు చక్కెర పరీక్షించి ఆసుపత్రిని సంప్రదించండి"),
    (r"level[- ]ground walking|walking.*flat ground|walk 10-15 minutes twice daily", "మొదటి 2 వారాలు సమతలమైన నేలపై రోజుకు 2 సార్లు 10-15 నిమిషాలు నడవండి; ఎక్కువ మెట్లు ఎక్కవద్దు"),
    (r"slowly increase your walking|gradually increase walking|gradual increase in walking", "మీ శక్తి మేరకు ప్రతిరోజూ నడకను నెమ్మదిగా పెంచుకోండి"),
    (r"pursed[- ]lip breathing", "డాక్టర్ నేర్పిన శ్వాస వ్యాయామాలు మరియు మీ శక్తి మేరకు రోజువారీ నడక చేయండి"),
    (r"deep breathing exercises", "మెలకువగా ఉన్నప్పుడు ప్రతి గంటకు 10 సార్లు లోతైన శ్వాస వ్యాయామాలు చేయండి"),
    (r"western toilet|squatting|cross-legged", "నేలపై కూర్చోవడం లేదా కాళ్ళు మడిచి కూర్చోవడం చేయవద్దు; వెస్ట్రన్ టాయిలెట్ మాత్రమే వాడండి"),
    (r"non-weight bearing|nwb operated", "శస్త్రచికిత్స చేసిన కాలిపై బరువు మోపవద్దు; వాకర్ లేదా క్రచెస్ సహాయంతో నడవండి"),
    (r"partial.*weight bearing|pwb \(toe touch\)", "శస్త్రచికిత్స చేసిన కాలిపై వాకర్ సహాయంతో కాలి వేళ్ల మేరకు మాత్రమే తేలికగా బరువు మోపండి"),
    (r"walk with walker.*full weight|mobilise with walker", "వాకర్ సహాయంతో మరియు తట్టుకోగల బరువుతో నడవండి"),
    (r"leg elevation|leg elevated|limb elevation|hand elevated", "విశ్రాంతి తీసుకునేటప్పుడు శస్త్రచికిత్స చేసిన కాలు లేదా చేతిని దిండుపై ఎత్తుగా ఉంచి వేళ్లను తరచుగా కదిలించండి"),
    (r"fall precautions|fall prevention", "పడిపోకుండా జాగ్రత్త: రాత్రి లైట్ వేసి ఉంచండి, జారే మ్యాట్‌లు తీసివేయండి మరియు ఆధారంతో నడవండి"),
    (r"knee (?:bending|rom) and quadriceps|knee rom \+ quadriceps", "ఫిజియోథెరపిస్ట్ నేర్పిన మోకాలి వ్యాయామాలను రోజుకు 3 నుండి 4 సార్లు చేయండి"),
    (r"ice pack|cryotherapy", "మోకాలిపై రోజుకు 3 నుండి 4 సార్లు 15 నుండి 20 నిమిషాలు ఐస్ ప్యాక్ ఉంచండి"),
    (r"cough hygiene|cover mouth while coughing", "దగ్గినప్పుడు నోరు మూసుకోండి, కఫాన్ని మూత ఉన్న డబ్బాలో ఉంచండి మరియు గదిలో గాలి బాగా ఆడేలా ఉంచండి"),
    (r"daily att|tb medicines daily", "టీబీ మందులను ఒక్క మోతాదు కూడా మానకుండా ప్రతిరోజూ తీసుకొని పూర్తి కోర్సును ముగించండి"),
    (r"family members to be screened|household contacts.*tb", "కుటుంబ సభ్యులందరికీ సమీప ఆరోగ్య కేంద్రంలో టీబీ పరీక్ష చేయించండి"),
    (r"orange-red.*urine|urine.*orange-red", "Rifampicin వల్ల మూత్రం నారింజ-ఎరుపు రంగులో రావడం సహజమే; భయపడనవసరం లేదు"),
    (r"ocps unreliable|contraceptive pills.*rifampicin", "Rifampicin వల్ల గర్భనిరోధక మాత్రల ప్రభావం తగ్గుతుంది కాబట్టి కండోమ్ లేదా IUCD వంటి పద్ధతులు వాడండి"),
    (r"immunisation of baby|baby's immunisation", "ఇచ్చిన కార్డు ప్రకారం శిశువుకు టీకాలు వేయించండి"),
    (r"contraception", "తదుపరి తనిఖీలో గర్భనిరోధక పద్ధతుల గురించి డాక్టర్‌తో మాట్లాడండి; కనీసం 2 సంవత్సరాల విరామం మంచిది"),
    (r"influenza and pneumococcal|flu \+ pneumococcal", "ఫ్లూ మరియు న్యూమోనియా టీకాలు వేయించుకోవడం మంచిది"),
    (r"monitor blood sugar.*prednisolone", "Prednisolone వాడే సమయంలో ప్రతిరోజూ రక్తంలో చక్కెర స్థాయిని పరీక్షించుకోండి"),
    (r"do not change blood[- ]thinner dose|inform doctor before starting any new medicine", "డాక్టర్ సలహా లేకుండా రక్తం పల్చగా చేసే మందు మోతాదును మార్చవద్దు; కొత్తగా ఏదైనా మందు ప్రారంభించే ముందు డాక్టర్‌కు తెలియజేయండి"),
    (r"if you get chest pain.*sit down|for chest pain: sit down|chest pain - sit, 1 tab sl", "ఛాతీ నొప్పి వస్తే వెంటనే కూర్చుని 1 మాత్ర నాలుక కింద ఉంచండి; నొప్పి తగ్గకపోతే 5 నిమిషాలకు ఒకసారి చొప్పున గరిష్టంగా 3 మాత్రల వరకు తీసుకోవచ్చు"),
]


def format_plain_date_te(iso_date: str) -> str:
    try:
        d = date.fromisoformat(iso_date)
        return f"{iso_date} ({TE_WEEKDAYS[d.weekday()]}, {d.day} {TE_MONTHS[d.month - 1]} {d.year})"
    except ValueError:
        return iso_date


def _translate_duration_te(dur_type: str, dur: str) -> str:
    if dur_type == "lifelong":
        return "జీవితాంతం ప్రతిరోజూ తీసుకోవాలి (మీ అంతట మీరు ఆపవద్దు)"
    if dur_type == "till_review":
        return "తదుపరి ఆసుపత్రి తనిఖీ (review) వరకు కొనసాగించాలి"
    m = re.match(r"^(\d+)\s+(day|days|week|weeks|month|months|year|years)$", dur.strip(), re.I)
    if m:
        n = m.group(1)
        u = m.group(2).lower()
        if u.startswith("d"):
            return f"{n} రోజుల వరకు"
        if u.startswith("w"):
            return f"{n} వారాల వరకు"
        if u.startswith("m"):
            return f"{n} నెలల వరకు"
        if u.startswith("y"):
            return f"{n} సంవత్సరం వరకు" if n == "1" else f"{n} సంవత్సరాల వరకు"
    return dur or "డాక్టర్ సూచించిన వరకు"


def _translate_freq_te(freq_code: str, slot_pattern: str | None) -> str:
    slot_map = {
        "1-0-0": "రోజుకు 1 సారి (ఉదయం)",
        "0-1-0": "రోజుకు 1 సారి (మధ్యాహ్నం)",
        "0-0-1": "రోజుకు 1 సారి (రాత్రి)",
        "1-0-1": "రోజుకు 2 సార్లు (ఉదయం మరియు రాత్రి)",
        "1-1-0": "రోజుకు 2 సార్లు (ఉదయం మరియు మధ్యాహ్నం)",
        "1-1-1": "రోజుకు 3 సార్లు (ఉదయం, మధ్యాహ్నం మరియు రాత్రి)",
        "½-0-½": "రోజుకు 2 సార్లు (ఉదయం మరియు రాత్రి)",
        "½-0-0": "రోజుకు 1 సారి (ఉదయం)",
        "0-0-½": "రోజుకు 1 సారి (రాత్రి)",
    }
    if slot_pattern and slot_pattern in slot_map:
        return slot_map[slot_pattern]
    return {
        "OD": "రోజుకు 1 సారి",
        "BD": "రోజుకు 2 సార్లు",
        "TDS": "రోజుకు 3 సార్లు",
        "QID": "రోజుకు 4 సార్లు",
        "HS": "రోజుకు 1 సారి (పడుకునే ముందు)",
        "SOS": "అవసరమైనప్పుడు మాత్రమే",
        "WEEKLY": "వారానికి 1 సారి",
        "CONTINUOUS_SIPS": "రోజంతా కొద్దికొద్దిగా",
    }.get(freq_code, "రోజుకు ఎన్ని సార్లు వేసుకోవాలో స్పష్టంగా లేదు")


def _translate_dose_phrase_te(dose: str) -> str:
    """Keep numbers and units in Latin script/Western digits while rendering count words cleanly in Telugu."""
    s = dose
    s = re.sub(r"(\d+)\s+minutes?\s+before breakfast", r"ఉదయం అల్పాహారానికి \1 నిమిషాల ముందు", s)
    s = re.sub(r"(\d+)\s+minutes?\s+before lunch", r"మధ్యాహ్న భోజనానికి \1 నిమిషాల ముందు", s)
    s = re.sub(r"(\d+)\s+minutes?\s+before dinner", r"రాత్రి భోజనానికి \1 నిమిషాల ముందు", s)
    s = s.replace("before breakfast", "ఉదయం అల్పాహారానికి ముందు")
    s = s.replace("before lunch", "మధ్యాహ్న భోజనానికి ముందు")
    s = s.replace("before dinner", "రాత్రి భోజనానికి ముందు")
    s = s.replace(", then ", ", ఆ తర్వాత ")
    s = s.replace("½ tablet of", "సగం (½) మాత్ర —")
    return s


def _translate_sos_indication_te(raw_ind: str) -> str:
    """Translate single or compound SOS indications naturally without dropping conditions or limits."""
    raw = raw_ind.strip()
    if not raw:
        return "అవసరమైనప్పుడు"
    ind_map = {
        "fever": "జ్వరం ఉన్నప్పుడు",
        "pain": "నొప్పి ఉన్నప్పుడు",
        "fever or pain": "జ్వరం లేదా నొప్పి ఉన్నప్పుడు",
        "fever / pain": "జ్వరం లేదా నొప్పి ఉన్నప్పుడు",
        "fever/pain": "జ్వరం లేదా నొప్పి ఉన్నప్పుడు",
        "pain/fever": "నొప్పి లేదా జ్వరం ఉన్నప్పుడు",
        "pain / fever": "నొప్పి లేదా జ్వరం ఉన్నప్పుడు",
        "pain or fever": "నొప్పి లేదా జ్వరం ఉన్నప్పుడు",
        "body pain": "ఒళ్లు నొప్పులు ఉన్నప్పుడు",
        "body ache": "ఒళ్లు నొప్పులు ఉన్నప్పుడు",
        "bodyache": "ఒళ్లు నొప్పులు ఉన్నప్పుడు",
        "severe pain": "తీవ్రమైన నొప్పి ఉన్నప్పుడు",
        "breathlessness": "శ్వాస ఆడనప్పుడు",
        "constipation": "మలబద్ధకం ఉన్నప్పుడు",
        "vomiting": "వాంతులు ఉన్నప్పుడు",
        "nausea": "వికారం ఉన్నప్పుడు",
        "acidity": "గ్యాస్ లేదా కడుపు మంట ఉన్నప్పుడు",
        "cough": "దగ్గు ఉన్నప్పుడు",
        "itching": "దురద ఉన్నప్పుడు",
    }
    low = raw.lower()
    if low in ind_map:
        return ind_map[low]

    parts = [p.strip() for p in re.split(r"\s+(?:or|and)\s+|/", raw, flags=re.I) if p.strip()]
    te_parts: List[str] = []
    for p in parts:
        pl = p.lower()
        if pl in ind_map:
            te_parts.append(ind_map[pl].replace(" ఉన్నప్పుడు", ""))
        elif re.search(r"fever", pl):
            m_t = re.search(r"(?:>|above)\s*(\d+(?:\.\d+)?)\s*([fc])?", pl)
            if m_t:
                unit_t = (m_t.group(2) or "F").upper()
                te_parts.append(f"{m_t.group(1)} {unit_t} కంటే ఎక్కువ జ్వరం")
            else:
                te_parts.append("జ్వరం")
        elif "body pain" in pl or "body ache" in pl:
            te_parts.append("ఒళ్లు నొప్పులు")
        else:
            te_parts.append(p)
    if te_parts:
        return " లేదా ".join(dict.fromkeys(te_parts)) + " ఉన్నప్పుడు"
    return f"{raw} ఉన్నప్పుడు"


def build_how_to_take_te(med: ParsedMedicine, dose_str: str) -> str:
    timing_te = TIMING_TE.get(med.timing_code or "", "")
    timing_part = f"{timing_te}, " if timing_te else ""

    if med.taper_steps:
        steps = ", ఆ తర్వాత ".join(
            f"{st['dose']} రోజుకు 1 సారి {st['duration_days']} రోజులు" for st in med.taper_steps
        )
        return f"మోతాదు క్రమంగా తగ్గిస్తూ {timing_part}తీసుకోండి: {steps}, ఆ తర్వాత ఆపివేయండి."

    if med.slot_doses:
        dur_te = _translate_duration_te(med.duration_type, med.duration)
        verb = "చర్మం కింద ఇంజెక్షన్ వేసుకోండి" if med.route == "SC" else "తీసుకోండి"
        return f"{_translate_dose_phrase_te(dose_str)} {verb}; {dur_te}."

    if med.dose_form == "ointment":
        freq_te = _translate_freq_te(med.frequency_code, med.slot_pattern)
        dur_te = _translate_duration_te(med.duration_type, med.duration)
        return f"గాయంపై పలుచగా {freq_te} రాయండి; {dur_te}."

    if med.is_half:
        freq_te = _translate_freq_te(med.frequency_code, med.slot_pattern)
        dur_te = _translate_duration_te(med.duration_type, med.duration)
        return f"{timing_part}{freq_te} సగం (½) మాత్ర ({med.dose}) తీసుకోండి; {dur_te}."

    if med.is_sos:
        dose_clean = _translate_dose_phrase_te(dose_str)
        interval_te = ""
        if getattr(med, "sos_interval", None):
            m_int = re.search(r"every\s+(\d+)\s*hour", med.sos_interval or "", re.I)
            if m_int:
                interval_te = f"ప్రతి {m_int.group(1)} గంటలకు ఒకసారి, "
        dur_suffix = f" ({_translate_duration_te(med.duration_type, med.duration)})" if med.duration else ""
        if med.route == "SL":
            base = f"ఛాతీ నొప్పి వచ్చినప్పుడు మాత్రమే 1 మాత్ర ({dose_clean}) నాలుక కింద పెట్టుకోండి."
        elif med.dose_form == "inhaler":
            base = f"{timing_part}{interval_te}శ్వాస ఆడనప్పుడు మాత్రమే {dose_clean} తీసుకోండి.{dur_suffix}"
        else:
            ind_te = _translate_sos_indication_te(med.sos_indication or "")
            if med.dose_form == "syrup":
                take_phrase = f"{dose_clean} సిరప్ తీసుకోండి"
            elif "tablet" not in dose_clean.lower() and re.search(r"\b(?:mg|mcg|iu|units?)\b", dose_clean, re.I):
                take_phrase = f"1 మాత్ర ({dose_clean}) తీసుకోండి"
            else:
                take_phrase = f"{dose_clean} తీసుకోండి"
            base = f"{timing_part}{interval_te}అవసరమైనప్పుడు మాత్రమే ({ind_te}) {take_phrase}.{dur_suffix}"
        for e in med.extra_instructions:
            m_max = re.search(r"(?:more than|maximum)\s+(\d+)\s+(tablets?|tabs?|capsules?|caps?|doses?|puffs?|sachets?)", e, re.I)
            m_apart = re.search(r"(\d+)\s+minutes?\s+apart,\s+(?:maximum|up to)\s+(\d+)\s+(tablets?|doses?)", e, re.I)
            if m_apart:
                base += f" నొప్పి తగ్గకపోతే {m_apart.group(1)} నిమిషాల తేడాతో 1 మాత్ర చొప్పున గరిష్టంగా {m_apart.group(2)} మాత్రల వరకు వేసుకోవచ్చు."
            elif "every 5 minutes" in e:
                base += " నొప్పి తగ్గకపోతే 5 నిమిషాలకు 1 మాత్ర చొప్పున గరిష్టంగా 3 మాత్రల వరకు వేసుకోవచ్చు."
            elif m_max:
                u_l = m_max.group(2).lower()
                u = (
                    "మాత్రల" if u_l.startswith("tab") else
                    "క్యాప్సూల్స్" if u_l.startswith("cap") else
                    "ప్యాకెట్ల" if u_l.startswith("sach") else
                    "సార్ల" if u_l.startswith("dose") else
                    "puffs"
                )
                base += f" 24 గంటల్లో {m_max.group(1)} {u} కంటే ఎక్కువ తీసుకోవద్దు."
        return re.sub(r"\s+", " ", base).strip()

    ambig_note = getattr(med, "ambiguous_instruction", None)
    if not med.dose and med.dose_form != "ointment":
        if not med.frequency_code:
            hint_te = f" (మూల సూచన: '{ambig_note}')" if ambig_note else ""
            return f"మోతాదు మరియు రోజుకు ఎన్ని సార్లు వేసుకోవాలో స్పష్టంగా లేదు{hint_te} — మందు వేసుకునే ముందు మీ డాక్టర్ లేదా నర్సును అడిగి నిర్ధారించుకోండి."
        return "మోతాదు స్పష్టంగా లేదు — మందు వేసుకునే ముందు మీ డాక్టర్ లేదా నర్సును అడిగి నిర్ధారించుకోండి."

    if ambig_note and not med.frequency_code:
        dose_clean_amb = _translate_dose_phrase_te(dose_str)
        return f"{dose_clean_amb} మందు వేసుకునే విధానం స్పష్టంగా లేదు (మూల సూచన: '{ambig_note}') — మందు వేసుకునే ముందు మీ డాక్టర్ లేదా నర్సును అడిగి నిర్ధారించుకోండి."

    if not med.frequency_code:
        dose_clean_nf = _translate_dose_phrase_te(dose_str)
        dur_suffix_nf = f" ({_translate_duration_te(med.duration_type, med.duration)})" if med.duration else ""
        return f"{dose_clean_nf} మోతాదు రోజుకు ఎన్ని సార్లు వేసుకోవాలో స్పష్టంగా లేదు{dur_suffix_nf} — మందు వేసుకునే ముందు మీ డాక్టర్ లేదా నర్సును అడిగి నిర్ధారించుకోండి."

    freq_te = _translate_freq_te(med.frequency_code, med.slot_pattern)
    if med.frequency_code == "HS" and med.timing_code in ("at_night", "at_bedtime"):
        timing_part = ""
    dur_te = _translate_duration_te(med.duration_type, med.duration)
    dose_clean = _translate_dose_phrase_te(dose_str)

    if med.route == "SC":
        action = f"{dose_clean} చర్మం కింద ఇంజెక్షన్ వేసుకోండి"
    elif med.route == "SL":
        action = f"1 మాత్ర ({dose_clean}) నాలుక కింద పెట్టుకోండి"
    elif med.dose_form == "inhaler":
        action = f"{dose_clean} పీల్చుకోండి"
    elif med.dose_form == "rotacap":
        action = f"1 క్యాప్సూల్ ({dose_clean}) Rotahaler ద్వారా పీల్చుకోండి (మింగవద్దు)"
    elif med.dose_form == "eye drops":
        action = f"{dose_clean} కంటిలో వేసుకోండి"
    elif med.dose_form == "syrup":
        action = f"{dose_clean} సిరప్ తాగండి"
    elif med.dose_form == "sachet":
        prep_note = ""
        for e in med.extra_instructions:
            m_prep = re.search(r"dissolve in (.+?)\.?$", e, re.I)
            if m_prep:
                ptxt = m_prep.group(1).strip()
                ptxt_te = (
                    ptxt.replace("boiled and cooled water", "మరిగించి చల్లార్చిన నీటి")
                    .replace("litre", "లీటరు")
                    .replace("liter", "లీటరు")
                    .replace("water", "నీటి")
                )
                prep_note = f" ({ptxt_te}లో కలపండి)"
        if med.frequency_code == "CONTINUOUS_SIPS":
            return f"1 ప్యాకెట్ ({dose_clean}){prep_note} రోజంతా కొద్దికొద్దిగా తాగండి; {dur_te}."
        action = f"1 ప్యాకెట్ ({dose_clean}){prep_note} కలిపి తీసుకోండి"
    elif med.dose_form == "capsule":
        action = f"1 క్యాప్సూల్ ({dose_clean}) తీసుకోండి"
    elif getattr(med, "component_details", None):
        combo_txt = " + ".join(f"{c['name']} {c['dose']}" for c in med.component_details)
        action = f"1 మాత్ర ({combo_txt}) తీసుకోండి"
    else:
        action = f"{dose_clean} తీసుకోండి" if "tablet" in dose_clean.lower() else f"1 మాత్ర ({dose_clean}) తీసుకోండి"

    extra_te = []
    for e in med.extra_instructions:
        if "spacer" in e.lower():
            extra_te.append("స్పేసర్ సహాయంతో వాడండి.")
        elif "rinse" in e.lower():
            extra_te.append("ప్రతిసారి వాడిన తర్వాత నీటితో నోరు పుక్కిలించి ఉమ్మేయండి.")
        elif "both eyes" in e.lower():
            extra_te.append("రెండు కళ్లలో వేసుకోండి.")
        elif "alcohol" in e.lower():
            extra_te.append("ఈ మందు వాడే సమయంలో మద్యం తాగవద్దు.")
        elif "same day" in e.lower():
            extra_te.append("ప్రతి వారం ఒకే రోజున తీసుకోండి.")
        elif "milk" in e.lower():
            extra_te.append("ఒక గ్లాసు పాలతో తీసుకోండి.")
        elif "abdomen" in e.lower():
            extra_te.append("పొట్ట భాగంలో చర్మం కింద వేసుకోండి.")

    tail = " " + " ".join(extra_te) if extra_te else ""
    return f"{timing_part}{freq_te} {action}; {dur_te}.{tail}".strip()


def _te_duration_from_text(low: str) -> str:
    m = re.search(r"\bfor\s+(\d+)\s*(days?|weeks?|months?|hours?)\b", low)
    if not m:
        return ""
    n, u = m.group(1), m.group(2).lower()
    if u.startswith("d"):
        return f"{n} రోజుల వరకు"
    if u.startswith("w"):
        return f"{n} వారాల వరకు"
    if u.startswith("m"):
        return f"{n} నెలల వరకు"
    if u.startswith("h"):
        return f"{n} గంటల వరకు"
    return ""


def translate_clinical_item_te(text_en: str) -> str:
    """Translate a clinical warning, diet, or activity line into natural Telugu without dropping numbers/details."""
    low = text_en.lower()

    # Medication avoidance prohibitions: preserve EVERY drug name and risk (e.g., bleeding)
    if re.search(r"\b(?:do not take|don't take|never take|avoid)\b.*\b(?:painkillers?|nsaids?|ibuprofen|diclofenac|aspirin)\b", low):
        drugs = re.findall(r"\b(Ibuprofen|Diclofenac|Aspirin|Naproxen|Aceclofenac|Etoricoxib|Ketorolac|NSAIDs?)\b", text_en, re.I)
        drug_list = ", ".join(dict.fromkeys(drugs)) if drugs else "నొప్పి మాత్రలు"
        risk_note = "రక్తస్రావం అయ్యే ప్రమాదం ఉన్నందున " if "bleed" in low else ""
        return f"{risk_note}{drug_list} వంటి నొప్పి మాత్రలు (painkillers) అస్సలు వేసుకోవద్దు."

    # Complete bed rest + explicit duration
    m_rest = re.search(r"\b(?:complete\s+)?bed\s*rest(?:\s+for\s+(\d+)\s*(days?|weeks?|months?))?\b", low)
    if m_rest:
        if m_rest.group(1):
            dur_u = "రోజుల" if m_rest.group(2).startswith("d") else ("వారాల" if m_rest.group(2).startswith("w") else "నెలల")
            return f"{m_rest.group(1)} {dur_u} పాటు పూర్తిగా బెడ్ రెస్ట్ (విశ్రాంతి) తీసుకోండి."
        return "డాక్టర్ సూచించినట్లు పూర్తి బెడ్ రెస్ట్ తీసుకోండి."

    # Explicit fluid volume + fluid list translations
    m_fluid_range = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:to|\-)\s*(\d+(?:\.\d+)?)\s*(litres?|liters?|l)\b.*\bfluid", low)
    if m_fluid_range:
        return f"ప్రతిరోజూ {m_fluid_range.group(1)} నుండి {m_fluid_range.group(2)} litres నీరు మరియు ద్రవాలు తాగండి."

    if re.search(r"\b(?:coconut water|buttermilk|ors)\b", low):
        items_te = []
        if "water" in low:
            items_te.append("నీరు (water)")
        if "coconut water" in low:
            items_te.append("కొబ్బరి నీరు")
        if "ors" in low:
            items_te.append("ORS")
        if "buttermilk" in low:
            items_te.append("మజ్జిగ")
        return ", ".join(items_te) + " వంటి ద్రవాలు ఎక్కువగా తీసుకోండి."

    if re.search(r"\bsoft\b.*\bhome[\-\s]*cooked\s+(?:food|diet|meals?)\b", low):
        return "మెత్తని, ఇంట్లో వండిన ఆహారం తినండి."

    # Specific dengue / post-op bleeding & red-flag signs
    if re.search(r"bleeding from gums or nose|gums.*nose", low):
        return "చిగుళ్ళ నుండి లేదా ముక్కు నుండి రక్తం రావడం"
    if re.search(
        r"\b(?:signs\s+of\s+low\s+sugar|low\s+(?:blood\s+)?sugar(?:\s+symptoms)?|hypoglyc[a]?emia)\b",
        low,
    ) and re.search(
        r"\b(?:shaki\w*|tremor\w*|confusion|3\s*tsp|glucose|sugar\s+in\s+water|drowsy|nothing\s+(?:by\s+mouth|orally))\b",
        low,
    ):
        return (
            "చక్కెర తగ్గిన లక్షణాలు (చెమటలు, వణుకు, అయోమయం): "
            "వెంటనే 3 చెంచాల గ్లూకోజ్ లేదా చక్కెర నీటిలో కలిపి తాగి ఆసుపత్రికి రండి; "
            "మగతగా ఉంటే నోటి ద్వారా ఏమీ ఇవ్వకండి"
        )
    if re.search(r"\b(?:low\s+(?:blood\s+)?sugar|hypoglyc[a]?emia)\b", low) and "sweat" in low:
        return "రక్తంలో చక్కెర స్థాయి అసాధారణంగా తగ్గడం (low blood sugar) లేదా విపరీతంగా చెమటలు పట్టడం"
    if re.search(r"\b(?:unusually\s+)?low\s+(?:blood\s+)?sugar\b", low):
        return "రక్తంలో చక్కెర స్థాయి అసాధారణంగా తగ్గడం (low blood sugar)"
    if re.search(r"chest heaviness.*(?:not|no)\s+settle.*nitroglycerin", low):
        return "1 Nitroglycerin మాత్ర వేసుకున్న తర్వాత కూడా ఛాతీలో బరువు లేదా నొప్పి తగ్గకపోవడం"
    if re.fullmatch(r"sweating\.?", low.strip()):
        return "చెమటలు పట్టడం"
    if re.search(r"low[\-\s]*salt", low) and re.search(r"diabet", low):
        return "ఉప్పు తక్కువగా (low-salt) మరియు చక్కెర, మిఠాయిలు లేని మధుమేహ ఆహారం (diabetic diet) తీసుకోండి."
    m_bw = re.search(r"\b(?:brisk\s+)?walk(?:ing)?\s+(?:for\s+)?(\d+)\s*(?:mins?|minutes?)\s*(daily|per day|a day)?", low)
    if m_bw:
        if "brisk" in low:
            return f"ప్రతిరోజూ {m_bw.group(1)} నిమిషాలు వేగంగా నడవండి (brisk walking)."
        return f"ప్రతిరోజూ {m_bw.group(1)} నిమిషాలు నడవండి."
    if re.search(r"\bmonitor\s+(?:your\s+)?(?:blood\s+)?sugar\b", low) and not re.search(
        r"\b(?:prednisolone|while\s+on|during|4\s+times|twice\s+weekly|every\s+\d+)\b",
        low,
    ):
        return "క్రమం తప్పకుండా రక్తంలో చక్కెర స్థాయిని పరీక్షించుకోండి."
    if re.search(r"black\s*/?\s*tarry\s*stools|black or tarry stools", low):
        return "నల్లని లేదా తారు రంగులో మలం రావడం"
    if re.search(r"red\s+spots\s+on\s+skin|petechiae|skin\s+spots", low):
        return "చర్మంపై ఎర్రని మచ్చలు కనిపించడం"
    if re.search(r"severe\s+stomach\s+pain", low):
        return "తీవ్రమైన కడుపు నొప్పి రావడం"
    if re.fullmatch(r"dizziness\.?", low.strip()):
        return "కళ్లు తిరగడం లేదా మగతగా ఉండటం"

    # Compositional lifting / strenuous exercise / activity restriction translator (preserves weights & durations)
    m_lift = re.search(r"(?:avoid|do not|no)\s+(?:heavy\s+)?lifting.*?(?:>\s*|more than\s+|over\s+|heavier than\s+)?(\d+(?:\.\d+)?)\s*(kg)", low)
    if m_lift:
        wt_txt = f"{m_lift.group(1)} {m_lift.group(2)}"
        parts = [f"{wt_txt} కంటే ఎక్కువ బరువు ఎత్తవద్దు"]
        if re.search(r"strenuous|heavy exercise|vigorous", low):
            parts.append("కఠినమైన వ్యాయామాలు చేయవద్దు")
        dur_te = _te_duration_from_text(low)
        joined = " మరియు ".join(parts)
        return f"{dur_te} {joined}.".strip() if dur_te else f"{joined}."

    # Compositional soft / bland diet + hydration
    if re.search(r"\b(?:soft|bland|light|easily digestible)\b.*\b(?:diet|food|meals?)\b", low) and re.search(
        r"\b(?:hydrat|water|fluids?|liquids?)\b", low
    ):
        dur_te = _te_duration_from_text(low)
        prefix = f"{dur_te} " if dur_te else ""
        return f"{prefix}తేలికపాటి, మృదువైన ఆహారం తీసుకోండి మరియు శరీరానికి సరిపడా నీరు, ద్రవాలు తాగండి."

    # Compositional multi-symptom extractor before single-phrase lookup so multi-clause red flags don't lose secondary symptoms
    multi_clauses: List[str] = []
    if re.search(r"\b(?:severe|worsening|increasing|persistent)\b.*\b(?:abdominal|belly|stomach)\s+pain\b", low):
        multi_clauses.append("తీవ్రమైన లేదా పెరుగుతున్న కడుపు నొప్పి రావడం")
    if re.search(r"\b(?:vomit|vomiting|nausea|unable to keep|tolerat)\b", low):
        multi_clauses.append("ఆగకుండా వాంతులు కావడం లేదా ఆహారం, నీరు తీసుకోలేకపోవడం")
    if re.search(r"\b(?:passing stool|pass stool|no stool|gas|flatus)\b", low):
        multi_clauses.append("మలం లేదా గాలి బయటకు రాకపోవడం")
    if len(multi_clauses) >= 2:
        return ", ".join(multi_clauses) + "."

    for pat, te in PHRASE_MAP_TE:
        if re.search(pat, low):
            # If the sentence carries extra explicit duration or weight/temperature not yet in matched Telugu, preserve it
            extras: List[str] = []
            dur_te = _te_duration_from_text(low)
            if dur_te:
                m_dur_num = re.search(r"(\d+)", dur_te)
                if m_dur_num and m_dur_num.group(1) not in te:
                    extras.append(dur_te)
            if re.search(r"strenuous|heavy exercise", low) and "వ్యాయామ" not in te:
                extras.append("కఠినమైన వ్యాయామాలు చేయవద్దు")
            if re.search(r"hydrat|plenty of water|adequate fluid|oral fluid", low) and "నీరు" not in te and "ద్రవ" not in te:
                extras.append("తగినంత నీరు మరియు ద్రవాలు తాగండి")
            if extras:
                return f"{te}; {' మరియు '.join(extras)}."
            return te

    # Compositional multi-symptom / multi-clause fallback
    clause_parts: List[str] = []
    if re.search(r"\b(?:fever|temperature)\b", low):
        m_temp = re.search(r"(10\d(?:\.\d+)?\s*(?:°?\s*f)?|3[89](?:\.\d+)?\s*(?:°?\s*c)?)", low)
        temp_s = f" ({m_temp.group(1).upper()})" if m_temp else ""
        clause_parts.append(f"జ్వరం{temp_s} రావడం")
    if re.search(r"\b(?:redness|swelling|pus|oozing|foul[- ]smelling|discharge)\b", low) and re.search(
        r"\b(?:wound|incision|cut|site|stitch|stitches)\b", low
    ):
        clause_parts.append("గాయం దగ్గర ఎరుపు, వాపు, చీము లేదా స్రావం రావడం")
    elif re.search(r"\bwound|incision|dressing|stitch|stitches|cut area\b", low):
        if re.search(r"clean and dry", low):
            clause_parts.append("గాయాన్ని లేదా కుట్ల ప్రాంతాన్ని శుభ్రంగా మరియు పొడిగా ఉంచండి")
        if re.search(r"shower|bathe|bath", low):
            clause_parts.append("స్నానం చేసిన తర్వాత గాయాన్ని మెల్లగా అద్ది పొడిగా ఉంచండి")
        if not clause_parts:
            clause_parts.append("గాయం మరియు కుట్ల శుభ్రతపై వైద్యుల సూచనలు పాటించండి")
    if re.search(r"\b(?:severe|worsening|increasing|persistent)\b.*\b(?:abdominal|belly|stomach)\s+pain\b", low):
        clause_parts.append("తీవ్రమైన లేదా పెరుగుతున్న కడుపు నొప్పి రావడం")
    if re.search(r"\b(?:vomit|vomiting|nausea|unable to keep|tolerat)\b", low):
        clause_parts.append("ఆగకుండా వాంతులు కావడం లేదా ఆహారం, నీరు తీసుకోలేకపోవడం")
    if re.search(r"\b(?:urine|urinary|passing stool|bowel|gas|flatus)\b", low):
        clause_parts.append("మూత్రం లేదా మలం/గాలి ఆగిపోవడం")
    if re.search(r"\b(?:breathless|shortness of breath|difficulty breathing|chest pain)\b", low):
        clause_parts.append("శ్వాస ఆడకపోవడం లేదా ఛాతీ నొప్పి రావడం")

    if clause_parts:
        nums = re.findall(r"\b\d+(?:\.\d+)?(?:\s*(?:mg/dl|mmHg|kg|g|l|litres?|liters?|ml|cm|days?|weeks?|months?|hours?|%))?\b", text_en, re.I)
        unmentioned = [n for n in nums if n.split()[0] not in " ".join(clause_parts)]
        suffix = f" ({', '.join(unmentioned)})" if unmentioned else ""
        return ", ".join(clause_parts) + suffix + "."

    # Structured fallback: map key English medical concepts to Telugu while retaining numbers/units
    nums = re.findall(r"\b\d+(?:\.\d+)?(?:\s*(?:mg/dl|mmHg|kg|g|l|litres?|liters?|ml|cm|days?|weeks?|months?|hours?|%|°?[FC]))?\b", text_en, re.I)
    num_note = f" ({', '.join(nums)})" if nums else ""
    if re.search(r"\b(?:follow|visit|review)\b", low):
        return f"సూచించిన తేదీన డాక్టర్ తనిఖీకి రండి{num_note}."
    if re.search(r"\b(?:diet|food|eat|drink|hydrat|water|fluid)\b", low):
        return f"ఆసుపత్రి సూచించిన ఆహారం మరియు నీరు/ద్రవాల నియమాలను పాటించండి{num_note}."
    if re.search(r"\b(?:walk|rest|exercise|lift|strenuous)\b", low):
        return f"ఆసుపత్రి సూచించిన విశ్రాంతి మరియు శారీరక శ్రమ నియమాలను పాటించండి{num_note}."
    if re.search(r"\b(?:wound|dressing|suture|stitch|incision)\b", low):
        return f"గాయం మరియు కుట్ల శుభ్రత విషయంలో డాక్టర్ సూచనలు పాటించండి{num_note}."
    return f"వైద్యులు సూచించిన జాగ్రత్తను తప్పకుండా పాటించండి{num_note}."


def _translate_age_sex_te(age_sex: str) -> str:
    if not age_sex:
        return ""
    s = age_sex.strip()
    s = re.sub(r"\b(\d+)\s*(?:years?|yrs?|y)\b", r"\1 సంవత్సరాలు", s, flags=re.I)
    s = re.sub(r"\bfemale\b|(?<=/)\s*f\b", lambda m: (" / " if "/" in m.group(0) else "") + "స్త్రీ", s, flags=re.I)
    s = re.sub(r"\bmale\b|(?<=/)\s*m\b", lambda m: (" / " if "/" in m.group(0) else "") + "పురుషుడు", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _translate_timing_from_text_te(timing_str: str, timing_code: Optional[str]) -> str:
    if timing_code and timing_code in TIMING_TE:
        return TIMING_TE[timing_code]
    low = (timing_str or "").lower().strip()
    if not low:
        return ""
    mapping = [
        ("empty stomach", TIMING_TE["empty_stomach"]),
        ("before breakfast and dinner", TIMING_TE["before_bf_dinner_30"]),
        ("30 minutes before breakfast", TIMING_TE["before_breakfast"]),
        ("30 minutes before meals", TIMING_TE["before_meals_30"]),
        ("15 minutes before meals", TIMING_TE["before_meals_15"]),
        ("before breakfast", "ఉదయం అల్పాహారానికి ముందు"),
        ("10 pm", TIMING_TE["at_10pm"]),
        ("after breakfast", TIMING_TE["after_breakfast"]),
        ("after lunch", TIMING_TE["after_lunch"]),
        ("after dinner", TIMING_TE["after_dinner"]),
        ("with dinner", TIMING_TE["with_evening_meal"]),
        ("evening meal", TIMING_TE["with_evening_meal"]),
        ("after food", TIMING_TE["after_food"]),
        ("with meals", TIMING_TE["after_food"]),
        ("before food", TIMING_TE["before_food"]),
        ("bedtime", TIMING_TE["at_bedtime"]),
        ("at night", TIMING_TE["at_night"]),
        ("morning", TIMING_TE["in_the_morning"]),
    ]
    for needle, val in mapping:
        if needle in low:
            return val
    return timing_str


def _translate_freq_from_med_obj(m_raw: Optional[ParsedMedicine], m_obj: Dict[str, Any]) -> str:
    if m_raw is not None:
        if m_raw.taper_steps:
            return "క్రమంగా తగ్గించే మోతాదు"
        return _translate_freq_te(m_raw.frequency_code, m_raw.slot_pattern)
    freq_low = (m_obj.get("frequency") or "").lower()
    if "sos" in freq_low:
        return _translate_freq_te("SOS", None)
    if "weekly" in freq_low or "week" in freq_low:
        return _translate_freq_te("WEEKLY", None)
    if "sip" in freq_low:
        return _translate_freq_te("CONTINUOUS_SIPS", None)
    if "qid" in freq_low or "four" in freq_low:
        return _translate_freq_te("QID", None)
    if "tds" in freq_low or "three" in freq_low:
        return _translate_freq_te("TDS", None)
    if "bd" in freq_low or "twice" in freq_low:
        return _translate_freq_te("BD", None)
    if "hs" in freq_low or "bedtime" in freq_low:
        return _translate_freq_te("HS", None)
    if "taper" in freq_low:
        return "క్రమంగా తగ్గించే మోతాదు"
    if not freq_low or "not specified" in freq_low or "unclear" in freq_low or "ambiguous" in freq_low:
        return _translate_freq_te("", None)
    return _translate_freq_te("OD", None)


def translate_followup_parts_te(fu: Dict[str, str]) -> Dict[str, str]:
    d_te = format_plain_date_te(fu["date"])
    whom = fu.get("with_whom") or "OPD"
    raw_purp = fu.get("purpose") or ""
    purp_low = raw_purp.lower()

    m_time = re.search(r"\b(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?|\d{1,2}\s*(?:AM|PM|am|pm))\b", raw_purp)
    time_te = f"{m_time.group(1).upper()} గంటలకు" if m_time else ""
    time_note = f" {time_te}" if time_te else ""

    purp_te = "డాక్టర్ తనిఖీ మరియు నివేదికల పరిశీలన కోసం"
    if "wound" in purp_low and ("suture" in purp_low or "stitch" in purp_low or "staple" in purp_low):
        purp_te = "గాయం తనిఖీ మరియు కుట్లు/స్టేపుల్స్ తీయించుకోవడానికి"
    elif "wound" in purp_low:
        purp_te = "గాయం తనిఖీ కోసం"
    elif "suture" in purp_low or "stitch" in purp_low or "staple" in purp_low:
        purp_te = "కుట్లు లేదా స్టేపుల్స్ తీయించుకోవడానికి"
    elif "pnc" in purp_low or "6 weeks" in purp_low:
        purp_te = "ప్రసవం తర్వాత 6 వారాల తనిఖీ కోసం"
    elif "bp" in purp_low:
        purp_te = "రక్తపోటు (BP) చార్ట్‌తో తనిఖీ కోసం"
    elif "fasting blood sugar" in purp_low:
        purp_te = "పరగడుపున రక్తంలో చక్కెర (Fasting Blood Sugar) నివేదికతో తనిఖీ కోసం"
    elif "sugar" in purp_low or "smbg" in purp_low:
        purp_te = "చక్కెర చార్ట్‌తో తనిఖీ కోసం"
    elif "hba1c" in purp_low:
        purp_te = "HbA1c మరియు తనిఖీ కోసం"
    elif "lipid" in purp_low:
        purp_te = "కొలెస్ట్రాల్ (lipid) రక్త పరీక్ష కోసం"
    elif "pft" in purp_low or "spirometry" in purp_low:
        purp_te = "శ్వాస పరీక్ష (PFT) కోసం"
    elif "lab" in purp_low or "rft" in purp_low:
        purp_te = "రక్త పరీక్షల కోసం"

    if "biopsy" in purp_low or "histopath" in purp_low:
        purp_te += " (బయాప్సీ నివేదిక పరిశీలనతో)"

    bring_codes = re.findall(r"\b(ECG|HbA1c|Hb|FBS|PPBS|CBC|INR|LFT|RFT|TSH|OGTT|PFT|X-ray|Weight chart|BP chart|sugar chart)\b", raw_purp, re.I)
    bring_note = ""
    if "repeat" in purp_low and "cbc" in purp_low:
        bring_note = " కొత్త Complete Blood Count (CBC) పరీక్ష నివేదికతో రావాలి."
    elif bring_codes:
        bring_note = " వెంట తీసుకురావలసినవి: " + ", ".join(dict.fromkeys(bring_codes)) + "."

    detail_te = f"{purp_te}.{bring_note}".strip()
    return {
        "date": fu.get("date") or "",
        "date_te": d_te,
        "time_te": time_te,
        "with_whom": whom,
        "purpose_te": detail_te,
        "line_te": f"- {d_te}{time_note}: {whom} — {detail_te}",
    }


def translate_followup_te(fu: Dict[str, str]) -> str:
    return translate_followup_parts_te(fu)["line_te"]


def render_telugu_care_plan(parsed: ParsedSummary, care_plan: Dict) -> Dict[str, str]:
    """Render complete, natural Telugu care plan keeping drug names, doses, numbers, and YYYY-MM-DD dates in Latin script."""
    hosp = (parsed.hospital_name or "").strip() or "మీ ఆసుపత్రి"
    lines: List[str] = [f"నా ఆరోగ్య సంరక్షణ ప్రణాళిక - {hosp}"]
    if parsed.patient_name:
        lines.append(f"రోగి పేరు: {parsed.patient_name}")
    if parsed.discharge_date:
        lines.append(f"ఆసుపత్రి నుండి ఇంటికి వెళ్లిన తేదీ: {format_plain_date_te(parsed.discharge_date)}")

    if parsed.diagnosis:
        lines.append("")
        lines.append("మీరు ఆసుపత్రిలో చేరిన కారణం")
        lines.append("వైద్యులు మీ ఆరోగ్య సమస్యకు చికిత్స చేసి ఇప్పుడు స్థిరమైన పరిస్థితిలో ఇంటికి పంపుతున్నారు.")

    lines.append("")
    lines.append("మీరు ప్రతిరోజూ వేసుకోవాల్సిన మందులు (సూచించిన విధంగానే తీసుకోండి)")
    for idx, (m_raw, m_obj) in enumerate(zip(parsed.medicines, care_plan["medicines"]), 1):
        lines.append(f"{idx}. {m_obj['name']}: {m_obj['dose']}")
        lines.append(f"   ఎలా తీసుకోవాలి: {build_how_to_take_te(m_raw, m_obj['dose'])}")
        purpose_te = DRUG_PURPOSE_TE.get(m_raw.generic_name or "", "")
        if not purpose_te and getattr(m_raw, "component_generics", None):
            comp_purps = [DRUG_PURPOSE_TE[g] for g in m_raw.component_generics if g in DRUG_PURPOSE_TE]
            if comp_purps:
                purpose_te = "; ".join(comp_purps)
        if purpose_te:
            lines.append(f"   ఇది దేనికి: {purpose_te}.")

    if parsed.continue_previous_medications:
        lines.append("* మీరు ముందు నుండి వాడుతున్న పాత మందులను డాక్టర్ చెప్పిన విధంగానే కొనసాగించండి (కొత్తగా మందులు ఊహించి మార్చవద్దు).")

    if parsed.stop_medicines:
        lines.append("")
        lines.append("ఇప్పుడు ఆపివేయాల్సిన మందులు")
        for s in parsed.stop_medicines:
            lines.append(f"- {s['display_name']} మందును ఆపివేయండి; ఇకపై తీసుకోవద్దు.")

    if care_plan["warning_signs"]:
        lines.append("")
        lines.append("ఈ లక్షణాలు కనిపిస్తే వెంటనే ఆసుపత్రికి రండి")
        for w in care_plan["warning_signs"]:
            lines.append(f"- {translate_clinical_item_te(w)}")

    if care_plan["diet"]:
        lines.append("")
        lines.append("ఆహారం మరియు పానీయాల సూచనలు")
        for d in care_plan["diet"]:
            lines.append(f"- {translate_clinical_item_te(d)}")

    if care_plan["activity"]:
        lines.append("")
        lines.append("విశ్రాంతి మరియు రోజువారీ పనులు")
        for a in care_plan["activity"]:
            lines.append(f"- {translate_clinical_item_te(a)}")

    if care_plan["wound_care"]:
        lines.append("")
        lines.append("గాయం మరియు కుట్ల సంరక్షణ")
        for wc in care_plan["wound_care"]:
            lines.append(f"- {translate_clinical_item_te(wc)}")

    if care_plan["other_advice"]:
        lines.append("")
        lines.append("ఇతర ముఖ్యమైన జాగ్రత్తలు")
        for oa in care_plan["other_advice"]:
            lines.append(f"- {translate_clinical_item_te(oa)}")

    if care_plan["follow_ups"]:
        lines.append("")
        lines.append("తదుపరి ఆసుపత్రి తనిఖీ తేదీలు")
        for fu in care_plan["follow_ups"]:
            lines.append(translate_followup_te(fu))

    lines.append("")
    lines.append(f"అత్యవసర పరిస్థితిలో {hosp} లోని 24 గంటల ఎమర్జెన్సీ (Casualty) విభాగానికి వెంటనే రండి.")
    lines.append("ఈ ప్రణాళికలో ఏదైనా అర్థం కాకపోతే, మందులు మార్చే ముందు మీ డాక్టర్ లేదా నర్సును తప్పక అడగండి.")

    return {
        "language_code": "te",
        "text": "\n".join(lines),
    }


def _match_parsed_medicine(idx: int, med_obj: Dict[str, Any], parsed_meds: List[ParsedMedicine]) -> Optional[ParsedMedicine]:
    if idx < len(parsed_meds):
        return parsed_meds[idx]
    target = (med_obj.get("name") or "").lower()
    for pm in parsed_meds:
        if pm.display_name.lower() == target or (pm.generic_name and pm.generic_name in target):
            return pm
    return None


def build_telugu_sheet_view(parsed: ParsedSummary, care_plan: Dict[str, Any]) -> Dict[str, Any]:
    """Build complete structured Telugu fields for Two-Sided A4 Sheet (presentation layer only)."""
    meds_te: List[Dict[str, str]] = []
    for idx, m_obj in enumerate(care_plan.get("medicines", [])):
        m_raw = _match_parsed_medicine(idx, m_obj, parsed.medicines)
        dose_te = _translate_dose_phrase_te(m_obj.get("dose") or "")
        freq_te = _translate_freq_from_med_obj(m_raw, m_obj)
        timing_te = (
            ""
            if (m_raw is not None and m_raw.slot_doses)
            else _translate_timing_from_text_te(m_obj.get("timing") or "", m_raw.timing_code if m_raw else None)
        )

        dur_raw = (m_obj.get("duration") or "").strip()
        if m_raw is not None:
            if m_raw.is_sos and not dur_raw:
                dur_te = "అవసరమైనప్పుడు మాత్రమే"
            else:
                dur_te = _translate_duration_te(m_raw.duration_type, dur_raw or m_raw.duration)
            how_te = build_how_to_take_te(m_raw, m_obj.get("dose") or "")
        else:
            if not dur_raw and "sos" in (m_obj.get("frequency") or "").lower():
                dur_te = "అవసరమైనప్పుడు మాత్రమే"
            else:
                dur_te = _translate_duration_te("", dur_raw)
            how_te = f"{timing_te + ', ' if timing_te else ''}{freq_te} {dose_te} తీసుకోండి; {dur_te}."

        meds_te.append({
            "name": m_obj.get("name") or "",
            "dose_te": dose_te,
            "frequency_te": freq_te,
            "timing_te": timing_te,
            "duration_te": dur_te,
            "how_to_take_te": how_te,
        })

    other_te = [translate_clinical_item_te(o) for o in care_plan.get("other_advice", [])]
    med_warnings_te = [
        translate_clinical_item_te(o)
        for o in care_plan.get("other_advice", [])
        if re.search(r"\b(?:do not take|don't take|never take|avoid)\b", o, re.I)
        and re.search(r"\b(?:painkiller|nsaids?|ibuprofen|diclofenac|aspirin|naproxen|medicine|medication|tablet|drug|dose)\b", o, re.I)
    ]

    return {
        "discharge_date_te": format_plain_date_te(parsed.discharge_date) if parsed.discharge_date else "—",
        "age_sex_te": _translate_age_sex_te(parsed.age_sex),
        "medicines": meds_te,
        "stop_medicines_te": [f"{s} మందును ఆపివేయండి; ఇకపై తీసుకోవద్దు." for s in care_plan.get("stop_medicines", [])],
        "continue_previous_te": (
            "మీరు ముందు నుండి వాడుతున్న పాత మందులను డాక్టర్ చెప్పిన విధంగానే కొనసాగించండి (కొత్తగా మందులు ఊహించి మార్చవద్దు)."
            if care_plan.get("continue_previous_medications")
            else ""
        ),
        "medication_warnings_te": med_warnings_te,
        "warning_signs_te": [translate_clinical_item_te(w) for w in care_plan.get("warning_signs", [])],
        "diet_te": [translate_clinical_item_te(d) for d in care_plan.get("diet", [])],
        "activity_te": [translate_clinical_item_te(a) for a in care_plan.get("activity", [])],
        "wound_care_te": [translate_clinical_item_te(w) for w in care_plan.get("wound_care", [])],
        "other_advice_te": other_te,
        "follow_ups_te": [translate_followup_parts_te(fu) for fu in care_plan.get("follow_ups", [])],
    }
