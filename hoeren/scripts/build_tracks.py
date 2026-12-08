import json
import os
import sys
import av
import numpy as np

def load_audio_16k(path):
    container = av.open(path)
    resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=16000)
    chunks = []
    for frame in container.decode(audio=0):
        for resampled in resampler.resample(frame):
            chunks.append(resampled.to_ndarray().reshape(-1))
    for resampled in resampler.resample(None):
        chunks.append(resampled.to_ndarray().reshape(-1))
    container.close()
    return np.concatenate(chunks).astype(np.float32)

def rms_envelope(audio, sr=16000, step_ms=10, win_ms=25):
    step = int(sr * step_ms / 1000)
    win = int(sr * win_ms / 1000)
    n = max(1, (len(audio) - win) // step + 1)
    env = np.zeros(n, dtype=np.float32)
    for i in range(n):
        seg = audio[i*step : i*step+win]
        env[i] = float(np.sqrt(np.mean(seg * seg) + 1e-12))
    return env

def refine_pair(env, raw_start, raw_end, prev_end=0.0, next_start=None, step_ms=10):
    noise = float(np.percentile(env, 15))
    thresh = max(noise * 3.0, 0.0055)
    n = len(env)
    dur = n * step_ms / 1000.0
    if next_start is None:
        next_start = dur

    def t_to_idx(t):
        return max(0, min(n - 1, int(round(t * 1000.0 / step_ms))))
    def idx_to_t(i):
        return round(i * step_ms / 1000.0, 3)

    # Refine start: walk back up to 0.30s (never before prev_end) to find silence just before word onset
    s_lo = t_to_idx(max(prev_end, raw_start - 0.30))
    s_idx = t_to_idx(raw_start)
    cur = s_idx
    while cur > s_lo and env[cur] > thresh:
        cur -= 1
    # Step 50ms earlier into silence if possible
    best_s = max(s_lo, cur - 5)
    # Pick minimum energy in small window [max(s_lo, best_s-4), min(s_idx, cur+1)]
    w_lo = max(s_lo, best_s - 4)
    w_hi = min(s_idx, cur + 1)
    if w_lo <= w_hi:
        best_s = w_lo + int(np.argmin(env[w_lo:w_hi+1]))

    # Refine end: walk forward up to 0.40s (never past next_start) until silence
    e_lo = t_to_idx(max(raw_start, raw_end - 0.25))
    e_hi = t_to_idx(min(next_start, raw_end + 0.40))
    e_idx = t_to_idx(raw_end)
    cur_e = e_idx
    if env[cur_e] > thresh:
        while cur_e < e_hi and env[cur_e] > thresh:
            cur_e += 1
        best_e = min(e_hi, cur_e + 6)
    else:
        last_loud = e_idx
        while last_loud > e_lo and env[last_loud] < thresh:
            last_loud -= 1
        best_e = min(e_hi, last_loud + 8)

    # Ensure minimum energy midpoint if best_e is right up against next_start
    return idx_to_t(best_s), idx_to_t(best_e)

# Structured, proofread sentence definitions built from Whisper word timestamps
# Each entry maps to exact word-time anchors (raw_start, raw_end) in pass1 and pass2
TRACKS_SPEC = [
    {
        "id": "beispiel",
        "file": "15-1_Beispiel.mp3",
        "badge": "Beispiel",
        "title": "Automatische Telefonauskunft — Firma Günthert",
        "subtitle": "示例 · 自动电话语音通知",
        "intro": {
            "de": "Sie hören eine automatische Telefonauskunft.",
            "zh": "您将听到一则自动电话语音通知。",
            "raw": (0.05, 2.95),
        },
        "repeat": {
            "de": "Sie hören jetzt den Text noch einmal.",
            "zh": "现在您将再听一遍这段录音。",
            "raw": (33.86, 36.40),
        },
        "sentences": [
            {
                "de": "Herzlich willkommen bei der Firma Günthert.",
                "zh": "诚挚欢迎致电 Günthert 公司。",
                "p1": (8.50, 10.94),
                "p2": (42.26, 44.54),
            },
            {
                "de": "Leider rufen Sie außerhalb unserer Geschäftszeiten an.",
                "zh": "很抱歉，您是在我们的营业时间之外来电。",
                "p1": (11.04, 13.66),
                "p2": (44.76, 47.28),
            },
            {
                "de": "Diese sind montags bis donnerstags von 9 bis 20 Uhr, freitags von 9 bis 19 Uhr.",
                "zh": "我们的营业时间为周一至周四 9:00 至 20:00，周五 9:00 至 19:00。",
                "p1": (14.22, 19.84),
                "p2": (47.82, 53.44),
            },
            {
                "de": "Sie haben jedoch die Möglichkeit, nach dem Signalton Ihren Namen und Ihre Telefonnummer zu hinterlassen.",
                "zh": "不过，您可以在提示音后留下您的姓名和电话号码。",
                "p1": (20.40, 25.34),
                "p2": (54.02, 58.96),
            },
            {
                "de": "Wir werden uns schnellstmöglich bei Ihnen melden.",
                "zh": "我们会尽快与您联系。",
                "p1": (25.78, 28.60),
                "p2": (59.40, 62.22),
            },
            {
                "de": "Besuchen Sie uns auch im Internet unter www.guenthert.de.",
                "zh": "也欢迎访问我们的网站 www.guenthert.de。",
                "p1": (28.84, 33.44),
                "p2": (62.48, 66.44),
            },
        ],
    },
    {
        "id": "text1",
        "file": "15-1_Text1.mp3",
        "badge": "Text 1",
        "title": "Durchsage im Radio — Kinderreisepass in Österreich",
        "subtitle": "短文 1 · 广播通知：奥地利儿童护照新规",
        "intro": {
            "de": "Sie hören eine Durchsage im Radio.",
            "zh": "您将听到一则广播通知。",
            "raw": (0.05, 2.59),
        },
        "repeat": {
            "de": "Sie hören jetzt den Text noch einmal.",
            "zh": "现在您将再听一遍这段录音。",
            "raw": (61.56, 63.74),
        },
        "sentences": [
            {
                "de": "Zum Abschluss unseres wöchentlichen Reisekuriers möchten wir Ihnen noch einen wichtigen Hinweis geben.",
                "zh": "在本期每周旅游快讯的最后，我们想再为您提供一条重要提示。",
                "p1": (4.30, 9.10),
                "p2": (64.98, 69.86),
            },
            {
                "de": "Wie vom Innenministerium beschlossen, benötigen ab 15. Juni Buben und Mädchen in Österreich schon ab der Geburt bei Auslandsreisen einen eigenen Reisepass.",
                "zh": "根据内政部的决定，自 6 月 15 日起，奥地利的男孩和女孩从出生起在出国旅行时就需要拥有自己的护照。",
                "p1": (9.78, 19.98),
                "p2": (70.54, 80.74),
            },
            {
                "de": "Es handelt sich dabei um eine Maßnahme gegen den weltweiten Kinderschmuggel.",
                "zh": "这是一项打击全球拐卖儿童行为的举措。",
                "p1": (20.40, 24.68),
                "p2": (80.74, 85.48),
            },
            {
                "de": "Der Ansturm auf die Passämter hat bereits eingesetzt, doch werden noch rund 1,2 Millionen Kinder einen eigenen Pass benötigen, wenn sie heuer im Sommerurlaub ins Ausland reisen wollen.",
                "zh": "护照办理处已经迎来了办证高峰，如果孩子们今年暑假想要出国旅游，仍将有约 120 万名儿童需要办理个人护照。",
                "p1": (24.82, 35.68),
                "p2": (85.68, 96.42),
            },
            {
                "de": "Wer keinen Pass hat, wird am Flughafen zurückgewiesen und darf nicht an Bord der Maschine.",
                "zh": "没有护照的人将在机场被拒绝登机，无法搭乘航班。",
                "p1": (36.34, 41.40),
                "p2": (97.06, 102.14),
            },
            {
                "de": "Für Babys bis zwei Jahre ist das Dokument gratis.",
                "zh": "两岁以下的婴儿可免费办理该证件。",
                "p1": (41.96, 44.98),
                "p2": (102.72, 105.72),
            },
            {
                "de": "Von zwei bis zwölf Jahre sind 30 Euro fällig.",
                "zh": "两岁至十二岁需缴纳 30 欧元。",
                "p1": (45.08, 48.92),
                "p2": (105.84, 109.26),
            },
            {
                "de": "Für ältere Kinder sind 75,90 Euro zu zahlen.",
                "zh": "年龄更大的儿童需支付 75.90 欧元。",
                "p1": (49.12, 53.48),
                "p2": (109.26, 113.74),
            },
            {
                "de": "Sollten Sie also eine Reise ins Ausland planen, kümmern Sie sich rechtzeitig um Beantragung des Reisepasses für Ihren Nachwuchs.",
                "zh": "因此，如果您计划出国旅行，请及时为您的孩子申请办理护照。",
                "p1": (53.52, 60.62),
                "p2": (114.50, 120.98),
            },
        ],
    },
    {
        "id": "text2",
        "file": "15-1_Text2.mp3",
        "badge": "Text 2",
        "title": "Automatische Telefonauskunft — Handelsblatt Hotline",
        "subtitle": "短文 2 · 自动电话语音：《商报》热线与在线语言课程",
        "intro": {
            "de": "Sie hören eine automatische Telefonauskunft.",
            "zh": "您将听到一则自动电话语音通知。",
            "raw": (0.11, 3.09),
        },
        "repeat": {
            "de": "Sie hören jetzt den Text noch einmal.",
            "zh": "现在您将再听一遍这段录音。",
            "raw": (66.26, 68.64),
        },
        "sentences": [
            {
                "de": "Sie sind mit der Hotline des Handelsblatts verbunden.",
                "zh": "您已接通《商报》（Handelsblatt）服务热线。",
                "p1": (8.42, 11.12),
                "p2": (74.11, 76.85),
            },
            {
                "de": "Wenn Sie eine Anzeige aufgeben wollen, wählen Sie die 1, Anzeigenschluss jeden Freitag, 15 Uhr.",
                "zh": "如果您想刊登广告，请按 1，广告截稿时间为每周五 15 点。",
                "p1": (11.72, 17.84),
                "p2": (77.37, 83.45),
            },
            {
                "de": "Wenn Sie sich über das Angebot unseres Online-Sprachkurses informieren wollen, wählen Sie die 2, das Angebot gilt nur bis zum Letzten des Monats.",
                "zh": "如果您想了解我们的在线语言课程优惠，请按 2，该优惠仅截至本月底。",
                "p1": (18.69, 28.15),
                "p2": (84.34, 93.80),
            },
            {
                "de": "Wollen Sie mit dem Sekretariat verbunden werden, wählen Sie die 3 oder warten Sie bitte.",
                "zh": "如果您想转接至秘书处，请按 3 或请稍候。",
                "p1": (28.37, 33.81),
                "p2": (93.86, 99.52),
            },
            {
                "de": "Sichern Sie sich jetzt Ihre Karriere am Arbeitsplatz.",
                "zh": "现在就为您的职场发展做好保障。",
                "p1": (35.40, 38.42),
                "p2": (101.18, 104.02),
            },
            {
                "de": "Wir bieten Ihnen den Online-Sprachkurs „WebPass Business English“, die flexible Alternative zum Privatunterricht, für 3 Monate und zum Preis von nur 99 Euro.",
                "zh": "我们为您提供在线语言课程“WebPass Business English”，作为一对一私教的灵活替代方案，为期 3 个月，价格仅需 99 欧元。",
                "p1": (38.92, 50.88),
                "p2": (104.56, 116.56),
            },
            {
                "de": "Bestellung unter www.handelsblatt-shop.com oder telefonisch unter 800-302-056.",
                "zh": "订购请访问 www.handelsblatt-shop.com，或致电 800-302-056。",
                "p1": (51.62, 60.90),
                "p2": (116.56, 126.70),
            },
            {
                "de": "Ich wiederhole: www.handelsblatt-shop.com.",
                "zh": "我重复一遍：www.handelsblatt-shop.com。",
                "p1": (60.90, 66.26),
                "p2": (126.88, 130.70),
            },
        ],
    },
    {
        "id": "text3",
        "file": "15-1_Text3.mp3",
        "badge": "Text 3",
        "title": "Wetterbericht im Radio — Berlin & Wochenende",
        "subtitle": "短文 3 · 广播天气预报：柏林及周末天气",
        "intro": {
            "de": "Sie hören den Wetterbericht im Radio.",
            "zh": "您将听到一则广播天气预报。",
            "raw": (0.08, 2.60),
        },
        "repeat": {
            "de": "Sie hören jetzt den Text noch einmal.",
            "zh": "现在您将再听一遍这段录音。",
            "raw": (60.14, 62.36),
        },
        "sentences": [
            {
                "de": "Guten Abend, meine Damen und Herren.",
                "zh": "女士们、先生们，晚上好。",
                "p1": (4.19, 5.83),
                "p2": (63.86, 65.94),
            },
            {
                "de": "Hören Sie jetzt das Wetter in Berlin für morgen, Donnerstag, 20. Juni, sowie die Wetterprognose für das kommende Wochenende.",
                "zh": "下面请收听明天（6 月 20 日星期四）的柏林天气，以及即将到来的周末天气预报。",
                "p1": (6.59, 13.41),
                "p2": (66.26, 73.10),
            },
            {
                "de": "Morgen gibt es einen Wechsel von Sonnenschein und Wolken, aber ohne Regenfälle.",
                "zh": "明天将是晴天与多云交替的天气，但没有降雨。",
                "p1": (14.17, 18.49),
                "p2": (73.90, 78.16),
            },
            {
                "de": "Im Tagesverlauf erreichen die Temperaturen Werte von 8 bis 18 Grad.",
                "zh": "白天全天气温在 8 到 18 摄氏度之间。",
                "p1": (19.11, 23.45),
                "p2": (78.78, 83.12),
            },
            {
                "de": "Der westnordwestliche Wind weht schwach bis mäßig.",
                "zh": "西北偏西风风力微弱至中等。",
                "p1": (24.17, 27.45),
                "p2": (83.68, 87.50),
            },
            {
                "de": "Am Freitag scheint häufig die Sonne, und es bleibt überall trocken.",
                "zh": "星期五阳光充足，各地均保持干燥无雨。",
                "p1": (27.45, 31.93),
                "p2": (87.66, 91.62),
            },
            {
                "de": "Bis zum Nachmittag steigen die Temperaturen auf Werte bis 24 Grad.",
                "zh": "截至下午，气温将升至最高 24 摄氏度。",
                "p1": (32.13, 36.13),
                "p2": (91.78, 95.86),
            },
            {
                "de": "Mäßiger Wind kommt aus südsüdöstlicher Richtung.",
                "zh": "中等风力来自东南偏南方向。",
                "p1": (36.87, 39.71),
                "p2": (96.54, 99.38),
            },
            {
                "de": "Am Samstag bestimmen Gewitter und Regen das Himmelsbild.",
                "zh": "星期六将以雷雨和降雨天气为主。",
                "p1": (40.67, 43.69),
                "p2": (100.36, 103.36),
            },
            {
                "de": "Hin und wieder kann aber auch die Sonne zum Vorschein kommen.",
                "zh": "不过太阳偶尔也会露面。",
                "p1": (44.35, 46.73),
                "p2": (104.04, 106.40),
            },
            {
                "de": "Die Temperaturen erreichen bis zum Nachmittag Höchstwerte um 29 Grad.",
                "zh": "到下午气温将达到 29 摄氏度左右的最高值。",
                "p1": (47.62, 51.78),
                "p2": (107.26, 111.46),
            },
            {
                "de": "In der Nacht sinken sie auf Werte um 13 Grad.",
                "zh": "夜间气温将降至 13 摄氏度左右。",
                "p1": (52.22, 55.14),
                "p2": (111.46, 114.80),
            },
            {
                "de": "Am Sonntag bleibt es überall trocken.",
                "zh": "星期日各地将持续干燥无雨。",
                "p1": (55.93, 58.85),
                "p2": (115.84, 118.06),
            },
        ],
    },
    {
        "id": "text4",
        "file": "15-1_Text4.mp3",
        "badge": "Text 4",
        "title": "Veranstaltungstipps — Queen's Lecture an der TU Berlin",
        "subtitle": "短文 4 · 广播活动推荐：柏林工业大学机器人讲座",
        "intro": {
            "de": "Sie hören Veranstaltungstipps im Radio.",
            "zh": "您将听到广播中的活动推荐。",
            "raw": (0.11, 2.91),
        },
        "repeat": {
            "de": "Sie hören jetzt den Text noch einmal.",
            "zh": "现在您将再听一遍这段录音。",
            "raw": (36.15, 38.19),
        },
        "sentences": [
            {
                "de": "Nun möchten wir den technisch Interessierten unter Ihnen eine Veranstaltung empfehlen.",
                "zh": "接下来，我们想向对技术感兴趣的听众推荐一场活动。",
                "p1": (4.42, 8.68),
                "p2": (39.61, 43.39),
            },
            {
                "de": "Noch sind die meisten Roboter in der Industrie zu finden.",
                "zh": "目前大多数机器人仍主要出现在工业领域。",
                "p1": (8.86, 11.42),
                "p2": (44.09, 46.63),
            },
            {
                "de": "Doch sie breiten sich zügig aus.",
                "zh": "但它们正在迅速普及。",
                "p1": (11.70, 13.36),
                "p2": (46.91, 48.61),
            },
            {
                "de": "Man findet sie im Krankenhaus, zu Hause, in der Küche und im Kinderzimmer, sagt Michael Brady.",
                "zh": "迈克尔·布雷迪（Michael Brady）表示，如今在医院、家里、厨房和儿童房里都能见到它们的身影。",
                "p1": (13.74, 19.16),
                "p2": (48.93, 54.37),
            },
            {
                "de": "Wo die Entwicklung hingeht, wie sich die Robotik entwickelt, darüber spricht der britische Onkologe und Informatiker am 14. Dezember um 17 Uhr bei der Queen's Lecture im Audimax der TU Berlin.",
                "zh": "关于机器人技术将走向何方以及如何发展，这位英国肿瘤学家兼计算机科学家将于 12 月 14 日 17 点在柏林工业大学大礼堂的“女王讲座”（Queen's Lecture）中发表演讲。",
                "p1": (20.20, 32.22),
                "p2": (54.56, 67.46),
            },
            {
                "de": "In englischer Sprache.",
                "zh": "讲座使用英语进行。",
                "p1": (32.98, 34.14),
                "p2": (68.18, 69.44),
            },
            {
                "de": "Eintritt frei.",
                "zh": "免费入场。",
                "p1": (34.36, 34.98),
                "p2": (69.66, 70.12),
            },
        ],
    },
    {
        "id": "text5",
        "file": "15-1_Text5.mp3",
        "badge": "Text 5",
        "title": "Nachricht auf dem Anrufbeantworter — Treffen im Zoo",
        "subtitle": "短文 5 · 电话留言：周日柏林动物园路线指引",
        "intro": {
            "de": "Sie hören eine Nachricht auf dem Anrufbeantworter.",
            "zh": "您将听到一则电话答录机留言。",
            "raw": (0.11, 3.15),
        },
        "repeat": {
            "de": "Sie hören jetzt den Text noch einmal.",
            "zh": "现在您将再听一遍这段录音。",
            "raw": (72.34, 74.38),
        },
        "sentences": [
            {
                "de": "Hallo Dennis, Claudia am Apparat.",
                "zh": "你好丹尼斯，我是克劳迪娅。",
                "p1": (7.40, 9.02),
                "p2": (79.09, 80.65),
            },
            {
                "de": "Ich hoffe, es geht dir gut.",
                "zh": "希望你一切都好。",
                "p1": (9.46, 10.56),
                "p2": (81.11, 82.17),
            },
            {
                "de": "Bei mir ist alles in Ordnung.",
                "zh": "我这边一切都很好。",
                "p1": (10.90, 12.06),
                "p2": (82.53, 83.69),
            },
            {
                "de": "Ich rufe dich wegen unserer Verabredung am Sonntag an.",
                "zh": "我打电话给你是为了周日我们约好的事。",
                "p1": (12.70, 14.98),
                "p2": (84.33, 86.59),
            },
            {
                "de": "Wir wollten doch zusammen in den Zoo gehen.",
                "zh": "我们不是约好一起去动物园嘛。",
                "p1": (15.30, 16.92),
                "p2": (86.59, 88.65),
            },
            {
                "de": "Weil du dich ja in der Stadt noch nicht so gut auskennst, beschreibe ich dir kurz, wie du da am besten hinkommst.",
                "zh": "因为你对这座城市还不太熟悉，我简单给你说一下怎么去最方便。",
                "p1": (17.72, 22.86),
                "p2": (89.34, 94.84),
            },
            {
                "de": "Also, du steigst am U-Bahnhof Afrikanische Straße in die U6 und fährst in Richtung Alt-Mariendorf bis zur Friedrichstraße.",
                "zh": "首先，你在地铁 Afrikanische Straße 站乘坐 U6 线，往 Alt-Mariendorf 方向坐到 Friedrichstraße 站。",
                "p1": (23.02, 34.03),
                "p2": (95.52, 105.70),
            },
            {
                "de": "Wenn ich mich nicht täusche, sind das sieben Stationen.",
                "zh": "如果我没记错的话，一共是七站。",
                "p1": (35.01, 37.37),
                "p2": (106.68, 109.62),
            },
            {
                "de": "Dann steigst du entweder in die U9 um oder du nimmst die S-Bahn in Richtung Spandau.",
                "zh": "然后你要么换乘 U9，要么乘坐开往 Spandau 方向的 S-Bahn 城铁。",
                "p1": (38.13, 44.11),
                "p2": (109.78, 115.80),
            },
            {
                "de": "So oder so.",
                "zh": "不管坐哪一种都行。",
                "p1": (44.92, 45.78),
                "p2": (115.89, 117.45),
            },
            {
                "de": "Du fährst bis zur Station Zoologischer Garten.",
                "zh": "你坐到 Zoologischer Garten（动物园）站下车。",
                "p1": (46.26, 49.46),
                "p2": (117.91, 121.25),
            },
            {
                "de": "Rechne, dass du für die Fahrt so etwa 35 Minuten brauchst.",
                "zh": "算下来这趟路程大概要花 35 分钟左右。",
                "p1": (50.77, 54.29),
                "p2": (122.30, 125.48),
            },
            {
                "de": "Wenn du aus dem Bahnhof rauskommst, siehst du direkt gegenüber den Eingang zum Zoo.",
                "zh": "你从车站出来后，正对面就能看到动物园的入口。",
                "p1": (55.21, 59.77),
                "p2": (126.80, 131.40),
            },
            {
                "de": "Da erwarte ich dich gegen 10 Uhr.",
                "zh": "我大概 10 点钟在那里等你。",
                "p1": (60.29, 62.13),
                "p2": (131.92, 133.76),
            },
            {
                "de": "Ruf mich zurück, wenn du noch etwas fragen möchtest.",
                "zh": "如果你还有什么想问的，给我回个电话。",
                "p1": (62.71, 64.83),
                "p2": (134.34, 136.46),
            },
            {
                "de": "Ich bin den ganzen Abend zu Hause.",
                "zh": "我整个晚上都在家。",
                "p1": (65.15, 66.71),
                "p2": (136.80, 138.34),
            },
            {
                "de": "Mach's gut.",
                "zh": "回见啦 / 保重。",
                "p1": (67.35, 67.85),
                "p2": (139.04, 139.40),
            },
        ],
    },
]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIO_DIR = os.path.join(ROOT, "media", "audio")
TRANSCRIPTS_DIR = os.path.join(ROOT, "media", "transcripts")

out_tracks = []
for t in TRACKS_SPEC:
    audio = load_audio_16k(os.path.join(AUDIO_DIR, "clips", t["file"]))
    dur = round(len(audio) / 16000.0, 3)
    env = rms_envelope(audio)

    # Build chronological list of all items to refine with non-overlapping neighbors
    timeline = []
    timeline.append(("intro", 0, t["intro"]["raw"][0], t["intro"]["raw"][1]))
    for idx, s in enumerate(t["sentences"]):
        timeline.append(("p1", idx, s["p1"][0], s["p1"][1]))
    timeline.append(("repeat", 0, t["repeat"]["raw"][0], t["repeat"]["raw"][1]))
    for idx, s in enumerate(t["sentences"]):
        timeline.append(("p2", idx, s["p2"][0], s["p2"][1]))

    refined = []
    for i, (kind, idx, rs, re) in enumerate(timeline):
        prev_end = refined[-1][3] if refined else 0.0
        next_start = timeline[i + 1][2] if i + 1 < len(timeline) else dur
        # Keep midpoint separation if raw boundaries touch
        mid_next = (re + next_start) / 2.0 if next_start > re else next_start
        s_t, e_t = refine_pair(env, rs, re, prev_end=prev_end, next_start=next_start)
        if e_t > next_start:
            e_t = round((re + next_start) / 2.0, 3)
        if s_t < prev_end:
            s_t = prev_end
        refined.append((kind, idx, s_t, e_t))

    intro_item = refined[0]
    p1_items = [x for x in refined if x[0] == "p1"]
    rep_item = [x for x in refined if x[0] == "repeat"][0]
    p2_items = [x for x in refined if x[0] == "p2"]

    sentences_out = []
    for idx, s in enumerate(t["sentences"]):
        sentences_out.append({
            "index": idx + 1,
            "de": s["de"],
            "zh": s["zh"],
            "p1": {"start": p1_items[idx][2], "end": p1_items[idx][3]},
            "p2": {"start": p2_items[idx][2], "end": p2_items[idx][3]},
        })

    out_tracks.append({
        "id": t["id"],
        "file": f"clips/{t['file']}",
        "badge": t["badge"],
        "title": t["title"],
        "subtitle": t["subtitle"],
        "duration": dur,
        "intro": {
            "de": t["intro"]["de"],
            "zh": t["intro"]["zh"],
            "start": intro_item[2],
            "end": intro_item[3],
        },
        "repeat": {
            "de": t["repeat"]["de"],
            "zh": t["repeat"]["zh"],
            "start": rep_item[2],
            "end": rep_item[3],
        },
        "sentences": sentences_out,
    })

os.makedirs(TRANSCRIPTS_DIR, exist_ok=True)
out_path = os.path.join(TRANSCRIPTS_DIR, "tracks.json")
with open(out_path, "w", encoding="utf-8") as fp:
    json.dump(out_tracks, fp, ensure_ascii=False, indent=2)

print(f"Wrote {out_path} with {len(out_tracks)} tracks.")
for tr in out_tracks:
    print(f"  {tr['file']} ({tr['duration']}s): {len(tr['sentences'])} sentences, intro={tr['intro']['start']}..{tr['intro']['end']}, repeat={tr['repeat']['start']}..{tr['repeat']['end']}")
