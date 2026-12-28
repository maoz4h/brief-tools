// The tool cards on the sales page. Every plugin in .claude-plugin/marketplace.json
// (except brief itself) needs one card here; .github/site-check/check.py fails the PR otherwise.
// A tool that is not out yet: "plugin": "" and "coming": true.
window.TOOLS = [
 {
  "plugin": "morning",
  "icon": "☀️",
  "en": [
   "Your morning, in one message",
   "What shipped, what each tool found, and what's waiting on you. Covers every day the computer slept."
  ],
  "he": [
   "הבוקר שלך בהודעה אחת",
   "מה עלה, מה כל כלי מצא ומה מחכה לך. כולל כל יום שהמחשב ישן."
  ]
 },
 {
  "plugin": "hq",
  "icon": "🫀",
  "en": [
   "A heartbeat that keeps things moving",
   "Every hour: what's waiting on you, your meetings saved to the right project, a note before the next one. Silent when nothing changed."
  ],
  "he": [
   "דופק שמזיז את העבודה",
   "כל שעה: מה מחכה לך, הפגישות נשמרות בפרויקט הנכון, ותזכורת קצרה לפני הפגישה הבאה. שקט כשאין חדש."
  ]
 },
 {
  "plugin": "quality",
  "icon": "🔍",
  "en": [
   "Checks that keep your setup honest",
   "Every week: are your tools still running, did merged work do what you asked, what's missing or stale in your Brief. Findings come as questions; nothing changes without your yes."
  ],
  "he": [
   "בדיקות ששומרות על המערכת כנה",
   "כל שבוע: האם הכלים שלך עדיין רצים, האם מה שמוזג עשה את מה שביקשת, ומה חסר או ישן ב-Brief שלך. הממצאים מגיעים כשאלות, ושום דבר לא משתנה בלי האישור שלך."
  ]
 },
 {
  "plugin": "safety-net",
  "icon": "🛟",
  "en": [
   "Lose the laptop, not your work",
   "Every night, the folders you choose go encrypted to your own cloud drive, with your Claude settings. You hear about it only when something's wrong."
  ],
  "he": [
   "מאבדים את המחשב, לא את העבודה",
   "כל לילה, התיקיות שבחרת עוברות מוצפנות לכונן הענן שלך, יחד עם ההגדרות של Claude. שומעים על זה רק כשמשהו לא בסדר."
  ]
 },
 {
  "plugin": "dev-loop",
  "icon": "🔒",
  "en": [
   "Publish code, not your life",
   "Before you push to a public repo, your own private words, files and secrets are checked. Each pull request gets a second read by Claude."
  ],
  "he": [
   "מפרסמים קוד, לא את החיים",
   "לפני כל דחיפה לריפו ציבורי, נבדקות המילים הפרטיות שלך, הקבצים שלך והסודות. כל בקשת מיזוג מקבלת עוד קריאה של Claude."
  ]
 },
 {
  "plugin": "worth-it",
  "icon": "🎯",
  "en": [
   "Is that post worth it?",
   "Paste a reel or post. Get Focus, Later or Skip, with ideas for your own projects."
  ],
  "he": [
   "שווה את הזמן?",
   "מדביקים ריל או פוסט. מקבלים: עכשיו, אחר כך או לדלג, עם רעיונות לפרויקטים שלך."
  ]
 },
 {
  "plugin": "newsletter",
  "icon": "📰",
  "en": [
   "A newsletter that reads for you",
   "Once a week, 3 to 6 new things picked by what you’re working on, with how to use each."
  ],
  "he": [
   "ניוזלטר שקורא בשבילך",
   "פעם בשבוע, 3 עד 6 דברים חדשים שנבחרו לפי מה שאתה עובד עליו, עם איך להשתמש בכל אחד."
  ]
 },
 {
  "plugin": "inbox-zero",
  "icon": "✉️",
  "en": [
   "Your email and calendar",
   "Twice a day: what needs you, what to archive or unsubscribe, and prep for today’s meetings. Read only."
  ],
  "he": [
   "המייל והיומן שלך",
   "פעמיים ביום: מה צריך אותך, מה לארכב או לבטל, והכנה לפגישות של היום. קריאה בלבד."
  ]
 },
 {
  "plugin": "humanizer",
  "icon": "✍️",
  "en": [
   "Writing that sounds like you",
   "Emails, posts and replies that don’t read as AI-written. English and Hebrew."
  ],
  "he": [
   "כתיבה שנשמעת כמוך",
   "מיילים, פוסטים ותשובות שלא נשמעים כמו AI. בעברית ובאנגלית."
  ]
 },
 {
  "plugin": "events-scout",
  "icon": "🎟️",
  "en": [
   "Events near you",
   "Once a week, 3 to 8 events for the coming week. Learns your taste from your ratings."
  ],
  "he": [
   "אירועים לידך",
   "פעם בשבוע, 3 עד 8 אירועים לשבוע הקרוב. לומד את הטעם שלך מהדירוגים."
  ]
 },
 {
  "plugin": "binge-scout",
  "icon": "🍿",
  "en": [
   "What to watch",
   "Once a month, series and movies for your taste, on the services you pay for."
  ],
  "he": [
   "מה לראות",
   "פעם בחודש, סדרות וסרטים לטעם שלך, בשירותים שאתה כבר משלם עליהם."
  ]
 },
 {
  "plugin": "job-scout",
  "icon": "💼",
  "en": [
   "Jobs that fit you",
   "Every day, new senior tech roles scored against your profile. Only the strong ones."
  ],
  "he": [
   "משרות שמתאימות לך",
   "כל יום, משרות טכנולוגיה בכירות חדשות מדורגות מול הפרופיל שלך. רק החזקות."
  ]
 },
 {
  "plugin": "",
  "icon": "🎵",
  "coming": true,
  "en": [
   "Music for you",
   "New albums and artists for your taste, and what’s worth a listen this week."
  ],
  "he": [
   "מוזיקה בשבילך",
   "אלבומים ואמנים חדשים לטעם שלך, ומה שווה האזנה השבוע."
  ]
 },
 {
  "plugin": "group-digest",
  "icon": "💬",
  "en": [
   "The kids’ WhatsApp groups, summed up",
   "Dates, what to bring, payments, in a few lines, and reminders go to your calendar when you say so. Your own kids’ photos are found on your Mac, so chats and faces never leave it."
  ],
  "he": [
   "קבוצות הוואטסאפ של הילדים, בתקציר",
   "תאריכים, מה להביא, תשלומים, בכמה שורות, ותזכורות נכנסות ליומן כשאתה מאשר. התמונות של הילדים שלך נמצאות על המחשב שלך, כך שההודעות והפנים לא יוצאות ממנו."
  ]
 },
 {
  "plugin": "trip-story",
  "icon": "🧭",
  "en": [
   "Your trip, as a story",
   "From your Google Timeline and photos: a page to share, a map link for friends, and an album ready to print. Your home stays out of it."
  ],
  "he": [
   "הטיול שלך, כסיפור",
   "מהטיימליין והתמונות שלך: עמוד לשתף, קישור למפה לחברים ואלבום מוכן להדפסה. הבית שלך נשאר בחוץ."
  ]
 }
];
