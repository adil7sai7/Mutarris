# -*- coding: utf-8 -*-
"""
محرك استخراج ومطابقة نصوص فقاعات المانغا مع ملفات ترجمة الأنمي (SRT / ASS)
يدعم:
- استخراج النصوص اليابانية آليًا من الفقاعات عبر نموذج Manga-OCR (ONNX) مع التخزين المؤقت
- ترتيب الفقاعات بصريًا وفق إطارات المانغا (بما في ذلك الإطارات المائلة والطولية)
- تحليل ملفات الترجمة بصيغتي SRT و ASS/SSA وتصفية الملاحظات والشعارات
- مطابقة ذكية (دمج M:1، تقسيم موزون 1:N، حفظ الرموز التعبيرية ♡ والمؤثرات الصوتية)
- تحديد الفوارق اللفظية بين نص المانغا ونص الحلقة لتلوينها بالأحمر
"""

import os
import sys
import re
import json
import html
from difflib import SequenceMatcher

import cv2
import numpy as np
from PIL import Image

try:
    import onnxruntime as ort
except ImportError:
    ort = None

try:
    import ai_runtime
except ImportError:
    ai_runtime = None

try:
    import pykakasi
    import jaconv
    _KKS = pykakasi.kakasi()
except ImportError:
    _KKS = None
    jaconv = None


EXPRESSIVE_SYMBOLS = ['♡', '♥', '♪', '♬', '★', '☆']

VOCAL_SFX_DICT = {
    'オッホン': 'احم...',
    'オルホン': 'احم...',
    'オルルボン': 'احم...',
    'ゴホ': 'كح...',
    'ゴホッ': 'كح!',
    'エヘン': 'احم...',
    'フーッ': 'فووو...',
    'フー': 'فووو...',
    'ふーっ': 'فووو...',
    'ふー': 'فووو...',
    'ふぅ': 'فووو...',
    'ゴク': 'بلع...',
    'ごく': 'بلع...',
    'ハァ': 'هاه...',
    'はぁ': 'هاه...',
    'はあ': 'هاه...',
    'ヒッ': 'هييك!',
    'ひっ': 'هييك!',
    'キャー': 'كيااا!',
    'ぎゃー': 'غيااا!',
    'ギャー': 'غيااا!',
}

MANGA_EXPRESSIONS_DICT = {
    'ウソ': 'كذب...',
    '嘘': 'كذب...',
    'うそ': 'كذب...',
    'うそっ': 'مستحيل!',
    'ウソッ': 'مستحيل!',
    'えっ': 'إيه؟',
    'え': 'إيه؟',
    'ええ': 'نعم...',
    'ええっ': 'إيه؟!',
    'エッ': 'إيه؟',
    'エエッ': 'إيه؟!',
    'ああ': 'آه...',
    'あ': 'آه...',
    'あっ': 'آه!',
    'アッ': 'آه!',
    'あぁ': 'آه...',
    'うん': 'أجل...',
    'うむ': 'همم...',
    'はい': 'نعم...',
    'いいえ': 'لا...',
    'いや': 'لا...',
    'いやっ': 'لا!',
    'ハッ': 'هاه!',
    'はっ': 'هاه!',
    'ふん': 'همف...',
    'フン': 'همف...',
    'へえ': 'حقًا...',
    'へー': 'حقًا...',
    'ホー': 'هو...',
    'ほほう': 'هوهو...',
    'ほー': 'هو...',
    'なるほど': 'فهمت...',
    'どうして': 'لماذا؟',
    'なんで': 'لماذا؟',
    '何で': 'لماذا؟',
    'まさか': 'لا يعقل...',
    'バカ': 'أحمق...',
    'ばか': 'أحمق...',
    '助けて': 'النجدة!',
    'やめて': 'توقف!',
    'しまっ': 'تبًا!',
    'しまった': 'تبًا!',
    'くそ': 'سحقًا...',
    'クソ': 'سحقًا...',
    'おい': 'مهلًا...',
    'オイ': 'مهلًا...',
    'ちょっと': 'لحظة...',
    '待って': 'انتظر...',
    'まて': 'انتظر...',
    '誰だ': 'من هناك؟',
    'だれ': 'من؟',
    '何だ': 'ما هذا؟',
    'なんだ': 'ما هذا؟',
    '何': 'ماذا؟',
    'なに': 'ماذا؟',
    'ナニ': 'ماذا؟',
    'なんやと': 'ماذا؟',
    'なんやて': 'ماذا قلت؟',
    'ホンマ': 'حقًا؟',
    'ほんま': 'حقًا؟',
    'せやかて': 'لكن...',
    'アホ': 'أحمق...',
    'あほ': 'أحمق...',
    'そうだ': 'صحيح...',
    'そうか': 'هكذا إذًا...',
    'そっか': 'فهمت...',
    'たしかに': 'بالتأكيد...',
    'ごめん': 'آسف...',
    'すまん': 'معذرة...',
    'ありがとう': 'شكرًا...',
    'お': 'أوه...',
    'オゥ': 'أوه...',
}

SMALL_TO_BIG = str.maketrans(
    'ぁぃぅぇぉァィゥェォゃゅょャュョ',
    'あいうえおあいうえおやゆよやゆよ'
)


from functools import lru_cache


_JP_VOWEL_ROW = {}
for _v_key, _v_chars in (
    ('a', 'あかさたなはまやらわがざだばぱゃゎ'),
    ('i', 'いきしちにひみりぎじぢびぴ'),
    ('u', 'うくすつぬふむゆるぐずづぶぷゅ'),
    ('e', 'えけせてねへめれげぜでべぺ'),
    ('o', 'おこそとのほもよろをごぞどぼぽょ'),
):
    for _ch in _v_chars:
        _JP_VOWEL_ROW[_ch] = _v_key

_JP_DIGIT_TO_KANJI = str.maketrans('0123456789', '〇一二三四五六七八九')
_SINGLE_KANJI_DIGIT_READ = {
    '〇': 'ぜろ', '零': 'ぜろ', '一': 'いち', '二': 'に', '三': 'さん',
    '四': 'よん', '五': 'ご', '六': 'ろく', '七': 'なな', '八': 'はち', '九': 'きゅう',
}
_JP_PURE_DOTS_RE = re.compile(r'^[\s\u3000・…\.。、,ー―—～〜~]+$')


def _collapse_jp_long_vowels(hira):
    """توحيد المدّ الصوتي الياباني (しゃー↔しゃあ، どー↔どう، きれー↔きれい، ゆうて↔いうて)."""
    if not hira:
        return ''
    t = hira.replace('いうて', 'ゆて').replace('いうた', 'ゆた')
    out = []
    prev_v = ''
    for ch in t:
        if (
            (ch == 'あ' and prev_v == 'a')
            or (ch == 'い' and prev_v in ('i', 'e'))
            or (ch == 'う' and prev_v in ('u', 'o'))
            or (ch == 'え' and prev_v == 'e')
            or (ch == 'お' and prev_v == 'o')
        ):
            continue
        out.append(ch)
        prev_v = _JP_VOWEL_ROW.get(ch, '')
    return ''.join(out)


def _collapse_jp_long_vowels_with_map(norm_chars, char_map):
    """نفس توحيد المدّ الصوتي مع الحفاظ الدقيق على نطاق كل حرف أصلي لإبراز الفوارق."""
    if not norm_chars:
        return norm_chars, char_map
    out_c = []
    out_m = []
    prev_v = ''
    for ch, span in zip(norm_chars, char_map):
        if out_c and (
            (ch == 'あ' and prev_v == 'a')
            or (ch == 'い' and prev_v in ('i', 'e'))
            or (ch == 'う' and prev_v in ('u', 'o'))
            or (ch == 'え' and prev_v == 'e')
            or (ch == 'お' and prev_v == 'o')
        ):
            prev_s, prev_e = out_m[-1]
            out_m[-1] = (min(prev_s, span[0]), max(prev_e, span[1]))
            continue
        out_c.append(ch)
        out_m.append(span)
        prev_v = _JP_VOWEL_ROW.get(ch, '')
    return out_c, out_m


def _normalize_jp_digits_and_variants(text):
    """توحيد الأرقام والعدادات وألفاظ القرابة اليابانية الشائعة قبل التحويل الصوتي."""
    if not text:
        return ''
    t = text
    if jaconv is not None:
        t = jaconv.z2h(t, kana=False, digit=True, ascii=True)
    for pat, rep in (
        (r'1人|一人', 'ひとり'),
        (r'2人|二人', 'ふたり'),
        (r'1杯|一杯', 'いっぱい'),
        (r'1本|一本', 'いっぽん'),
        (r'2階|二階', 'にかい'),
        (r'一晩', 'ひとばん'),
        (r'明日', 'あした'),
        (r'家中', 'いえじゅう'),
        (r'早よ', 'はよ'),
        (r'小っさい', 'ちっさい'),
        (r'迷た', 'まよた'),
        (r'迷て', 'まよて'),
        (r'思て', 'おもて'),
        (r'って言う', 'っていう'),
        (r'(?<=[なの])臭い|(?<=いい)臭い|(?<=すごい)臭い|臭い(?=[がをの])', 'におい'),
        (r'陽(?=[がはをもの])', 'ひ'),
        (r'お義兄さん|お兄さん', 'おにいさん'),
        (r'お義姉さん|お姉さん', 'おねえさん'),
        (r'言うて', 'ゆうて'),
        (r'言うた', 'ゆうた'),
        (r'仲良う', 'なかよう'),
        (r'仲よー', 'なかよう'),
    ):
        t = re.sub(pat, rep, t)
    t = re.sub(r'(?<![0-9])[0-9](?![0-9])', lambda m: m.group(0).translate(_JP_DIGIT_TO_KANJI), t)
    return t


@lru_cache(maxsize=16384)
def to_hiragana(text):
    if not text:
        return ''
    t = _normalize_jp_digits_and_variants(text)
    sudachi_tok, sudachi_mode = _get_sudachi_tokenizer()
    if sudachi_tok is not None and sudachi_mode is not None:
        try:
            compact = re.sub(
                r'(?<=[\u3040-\u309f])[\s\u3000]+(?=[\u3040-\u30ff\u4e00-\u9fff々〆ヶー])'
                r'|(?<=[\u3040-\u30ff\u4e00-\u9fff々〆ヶー])[\s\u3000]+(?=[\u3040-\u309f])',
                '',
                t,
            )
            parts = []
            for m in sudachi_tok.tokenize(compact, sudachi_mode):
                surf = m.surface()
                if not surf:
                    continue
                if m.is_oov() or not _KANJI_CHAR_RE.search(surf):
                    if surf in _SINGLE_KANJI_DIGIT_READ:
                        parts.append(_SINGLE_KANJI_DIGIT_READ[surf])
                    else:
                        parts.append(_kata_to_hira_safe(surf))
                else:
                    r = _kata_to_hira_safe(m.reading_form() or surf)
                    if surf == '私' and m.part_of_speech() and m.part_of_speech()[0] == '代名詞' and r == 'わたくし':
                        r = 'わたし'
                    parts.append(r)
            hira = ''.join(parts)
            return jaconv.z2h(hira, kana=False, digit=True, ascii=True) if jaconv is not None else hira
        except Exception:
            pass
    if _KKS is None or jaconv is None:
        return t
    res = _KKS.convert(t)
    hira = ''.join(item['hira'] for item in res)
    return jaconv.z2h(hira, kana=False, digit=True, ascii=True)


def extract_expressive_symbols(jp_text):
    if not jp_text:
        return []
    return [sym for sym in EXPRESSIVE_SYMBOLS if sym in jp_text]


@lru_cache(maxsize=16384)
def strip_cc_annotations(text):
    """إزالة أسماء المتحدثين والمؤثرات الصوتية والفوريغانا المدمجة من نصوص الحلقة اليابانية"""
    if not text:
        return ''
    t = re.sub(r'（[^）]*）', '', text)
    t = re.sub(r'\([^\)]*\)', '', t)

    if _KKS is not None:
        def _strip_furi(m):
            kanji = m.group(1)
            after = m.group(2)
            after_nospace = re.sub(r'[\s　]+', '', after)
            k_hira = ''.join(item['hira'] for item in _KKS.convert(kanji))
            if k_hira and after_nospace.startswith(k_hira):
                consumed = 0
                idx = 0
                while idx < len(after) and consumed < len(k_hira):
                    if after[idx] not in ' 　':
                        consumed += 1
                    idx += 1
                return kanji + after[idx:]
            return m.group(0)

        t = re.sub(r'([\u4e00-\u9fff]+)([\u3040-\u309f\s　]+)', _strip_furi, t)

    t = re.sub(r'水無怜奈みずなし[\s　]*れな', '水無怜奈', t)
    t = re.sub(r'昇岳寺しょうがくじ', '昇岳寺', t)
    t = re.sub(r'買こうて', '買うて', t)
    t = re.sub(r'日売にちうり', '日売', t)
    return t.strip()


@lru_cache(maxsize=16384)
def normalize_jp_for_match(text):
    if not text:
        return ''
    t = strip_cc_annotations(text)
    if jaconv is not None:
        t = jaconv.z2h(t, kana=False, digit=True, ascii=True)
    if len(t) > 10:
        t = re.sub(r'^(?:オッホン|オルホン|オルルボン|ゴホッ?)', '', t)
    t = t.replace('うわあ', 'わあ').replace('わぁ', 'わあ')
    t = t.replace('ありがとォ', 'ありがとう').replace('ありがとぉ', 'ありがとう')
    t = t.replace('なんじゃねえのか', 'なんじゃないのか')
    t = t.replace('どーした', 'どうした').replace('ホー', 'ほう').replace('ホゥ', 'ほう')
    t = t.replace('開鎖', '閉鎖')
    t = t.translate(str.maketrans('ぁぃぅぇぉ', 'あいうえお'))
    t = re.sub(r'[\s\n\r\t―ー—～〜~…・、。！？!?\.\,♡♥♪♬★☆「」『』“”\"\'`]+', '', t)
    return t


SMALL_KANA_NORM_TABLE = str.maketrans(
    'ぁぃぅぇぉゃゅょゎァィゥェォャュョヮヵヶ',
    'あいうえおやゆよわあいうえおやゆよわかけ'
)

@lru_cache(maxsize=16384)
def normalize_jp_kana(text):
    t = normalize_jp_for_match(text)
    hira = to_hiragana(t)
    hira = hira.translate(SMALL_KANA_NORM_TABLE)
    hira = hira.replace('っ', '')
    hira = _collapse_jp_long_vowels(hira)
    return hira


_EXTRA_SYN_MAP = {}
for _syn_gid, _syn_words in (
    (-101, ('私', 'わたし', 'あたし', 'アタシ', 'わし', 'ワシ')),
    (-102, ('俺', 'おれ', 'オレ', '僕', 'ぼく', 'ボク')),
    (-103, ('殺す', '殺さ', '殺し', '殺害')),
    (-104, ('死ぬ', '死ん', '亡くなる', '亡くなっ')),
    (-105, ('死体', '遺体')),
):
    for _sw in _syn_words:
        _EXTRA_SYN_MAP.setdefault(_sw, []).append(_syn_gid)

_HARMLESS_PARTICLE_KANA = {
    'わ', 'わい', 'わよ', 'わね', 'さ', 'ね', 'ねえ', 'な', 'なあ', 'よ', 'よね', 'よな',
    'ぞ', 'ぜ', 'もん', 'もの', 'の', 'のよ', 'のね', 'や', 'やん', 'やんか', 'やんけ',
    'けん', 'けえ', 'け', 'かな', 'かしら', 'っけ', 'て', 'って', 'ん', 'ねん', 'ねや',
    'で', 'だわ', 'だよ', 'だね', 'だな', 'かい', 'かいね', 'かいな', 'だがな', 'ですわ',
    'ですに', 'すな', 'すか', 'じゃ', 'じゃん',
}
_HARMLESS_FILLER_KANA = {
    'あ', 'ああ', 'ま', 'まあ', 'は', 'はあ', 'ふ', 'ふう', 'う', 'うん', 'え', 'ええ',
    'お', 'おお', 'おい', 'ねえ', 'ほら', 'あの', 'その', 'いや', 'いやあ', 'うふ',
    'はは', 'へえ', 'ほう', 'さあ', 'そら',
}
_CLAUSE_BOUNDARY_CHARS = set('…・、。！？!?—―　 「」『』“”"\'.(),;:~〜～')


@lru_cache(maxsize=16384)
def _tokenize_with_spans_and_syns(text):
    """تحليل النص الياباني إلى مقاطع مع حدودها الأصلية ومجموعات المرادفات المدمجة (SudachiPy)."""
    if not text:
        return ()
    sudachi_tok, sudachi_mode = _get_sudachi_tokenizer()
    if sudachi_tok is None or sudachi_mode is None:
        return ()
    try:
        compact_chars = []
        idx_map = []
        t_len = len(text)
        for ic, ch in enumerate(text):
            if (
                ch.isspace()
                and 0 < ic < t_len - 1
                and _JP_CHAR_NO_SPACE_RE.match(text[ic - 1])
                and _JP_CHAR_NO_SPACE_RE.match(text[ic + 1])
                and ('\u3040' <= text[ic - 1] <= '\u309f' or '\u3040' <= text[ic + 1] <= '\u309f')
            ):
                continue
            compact_chars.append(ch)
            idx_map.append(ic)
        if not compact_chars:
            return ()
        out = []
        c_pos = 0
        for m in sudachi_tok.tokenize(''.join(compact_chars), sudachi_mode):
            surf = m.surface()
            if not surf:
                continue
            cs, ce = c_pos, c_pos + len(surf)
            c_pos = ce
            if ce > len(idx_map):
                break
            os_i = idx_map[cs]
            oe_i = idx_map[ce - 1] + 1
            pos_info = m.part_of_speech() or ()
            pos0 = pos_info[0] if len(pos_info) > 0 else ''
            pos1 = pos_info[1] if len(pos_info) > 1 else ''
            raw_r = _kata_to_hira_safe(m.reading_form() or surf)
            if surf == '私' and pos0 == '代名詞' and raw_r == 'わたくし':
                raw_r = 'わたし'
            syn_set = set()
            try:
                for gid in (m.synonym_group_ids() or ()):
                    syn_set.add(int(gid))
            except Exception:
                pass
            for key in (surf, m.dictionary_form() or ''):
                for eg in _EXTRA_SYN_MAP.get(key, ()):
                    syn_set.add(eg)
            out.append((os_i, oe_i, surf, raw_r, pos0, pos1, tuple(sorted(syn_set))))
        return tuple(out)
    except Exception:
        return ()


def _synonym_boosted_ratio(text_a, text_b):
    """رفع نسبة التشابه عند احتواء النصين على مرادفات متطابقة في معجم SudachiPy (مثل 死んだ ↔ 亡くなった)."""
    if not text_a or not text_b:
        return 0.0
    if not (_KANJI_CHAR_RE.search(text_a) and _KANJI_CHAR_RE.search(text_b)):
        return 0.0
    toks_a = _tokenize_with_spans_and_syns(text_a)
    toks_b = _tokenize_with_spans_and_syns(text_b)
    if not toks_a or not toks_b:
        return 0.0
    syns_a = {}
    for _, _, _, rh, _, _, sids in toks_a:
        for sid in sids:
            syns_a.setdefault(sid, set()).add(rh)
    shared_map = {}
    next_id = 0
    for _, _, _, rh, _, _, sids in toks_b:
        for sid in sids:
            if sid in syns_a and sid not in shared_map:
                if any(r_a != rh for r_a in syns_a[sid]):
                    shared_map[sid] = f'◆{chr(0xe000 + (next_id % 4096))}◆'
                    next_id += 1
    if not shared_map:
        return 0.0

    def _canon(toks):
        parts = []
        for _, _, surf, rh, _, _, sids in toks:
            rep = None
            for sid in sids:
                if sid in shared_map:
                    rep = shared_map[sid]
                    break
            if rep is not None:
                parts.append(rep)
            else:
                k = normalize_jp_kana(surf)
                if k:
                    parts.append(k)
        return ''.join(parts)

    ca = _canon(toks_a)
    cb = _canon(toks_b)
    if not ca or not cb:
        return 0.0
    return SequenceMatcher(None, ca, cb).ratio()


def has_real_diff(mask):
    """التحقق من وجود فارق حقيقي (أحمر = 1) في القناع، مع تجاهل المرادفات والحشو (الأخضر = 2)."""
    return any(v == 1 or v is True for v in (mask or ()))


def _downgrade_soft_diffs(manga_jp, anime_jp, m_diff, a_diff):
    """خفض درجة المرادفات التلقائية وأدوات التذييل/الحشو الشفهي غير المؤثرة من الأحمر (1) إلى الأخضر (2)."""
    if not (any(v == 1 for v in m_diff) or any(v == 1 for v in a_diff)):
        return
    m_toks = _tokenize_with_spans_and_syns(manga_jp)
    a_toks = _tokenize_with_spans_and_syns(anime_jp)
    if not m_toks or not a_toks:
        return

    def _mark_green(diff_arr, s_i, e_i):
        for p in range(max(0, s_i), min(len(diff_arr), e_i)):
            if diff_arr[p] == 1:
                diff_arr[p] = 2

    def _has_red(diff_arr, s_i, e_i):
        return any(diff_arr[p] == 1 for p in range(max(0, s_i), min(len(diff_arr), e_i)))

    def _downgrade_trailing_aux(toks, idx, diff_arr):
        cur = idx
        while cur + 1 < len(toks):
            ns, ne, nsurf, _, npos0, _, _ = toks[cur + 1]
            if npos0 == '助動詞' and nsurf in ('だ', 'た', 'て', 'で', 'れ', 'られ', 'ない', 'ん', 'せ', 'させ', 'ず'):
                _mark_green(diff_arr, ns, ne)
                cur += 1
            else:
                break

    # 1) المرادفات التلقائية عبر SudachiPy + قائمة التخفيفات الشائعة
    m_red_toks = [(i, t) for i, t in enumerate(m_toks) if t[6] and _has_red(m_diff, t[0], t[1])]
    a_red_toks = [(i, t) for i, t in enumerate(a_toks) if t[6] and _has_red(a_diff, t[0], t[1])]
    if m_red_toks and a_red_toks:
        for mi, mt in m_red_toks:
            m_syns = set(mt[6])
            for ai, at in a_red_toks:
                if m_syns & set(at[6]):
                    _mark_green(m_diff, mt[0], mt[1])
                    _mark_green(a_diff, at[0], at[1])
                    _downgrade_trailing_aux(m_toks, mi, m_diff)
                    _downgrade_trailing_aux(a_toks, ai, a_diff)

    # زوج التلطيف المركب الشائع في الأنمي: 首を吊 ↔ 自殺
    for s1, d1, s2, d2 in ((manga_jp, m_diff, anime_jp, a_diff), (anime_jp, a_diff, manga_jp, m_diff)):
        if '首を吊' in s1 and '自殺' in s2:
            i1 = s1.find('首を吊')
            i2 = s2.find('自殺')
            if _has_red(d1, i1, i1 + 3) and _has_red(d2, i2, i2 + 2):
                _mark_green(d1, i1, i1 + 3)
                _mark_green(d2, i2, i2 + 2)

    # 2) أدوات التذييل والحشو الشفهي غير المؤثرة في المعنى (わ / さ / ね / な / ねぇ / ああ / まあ ...)
    matched_spoken = sum(
        1 for i, c in enumerate(manga_jp)
        if m_diff[i] != 1 and c not in _CLAUSE_BOUNDARY_CHARS
    )
    if matched_spoken < 2:
        return

    for text, toks, diff_arr in ((manga_jp, m_toks, m_diff), (anime_jp, a_toks, a_diff)):
        n_t = len(text)
        for ti, (ts, te, surf, _, pos0, pos1, _) in enumerate(toks):
            if not _has_red(diff_arr, ts, te):
                continue
            tk = normalize_jp_kana(surf)
            if not tk:
                continue
            prev_is_b = (ts == 0) or (text[ts - 1] in _CLAUSE_BOUNDARY_CHARS) or (diff_arr[ts - 1] == 2)
            next_is_b = (te >= n_t) or (text[te] in _CLAUSE_BOUNDARY_CHARS)
            if not next_is_b and ti + 1 < len(toks):
                npos0, npos1 = toks[ti + 1][4], toks[ti + 1][5]
                if npos0 == '助詞' and npos1 in ('終助詞', '間投助詞'):
                    next_is_b = True
                elif npos0 == '補助記号':
                    next_is_b = True
            at_boundary = prev_is_b or next_is_b
            if pos0 == '助詞' and pos1 in ('終助詞', '間投助詞') and len(surf) <= 3:
                _mark_green(diff_arr, ts, te)
            elif tk in _HARMLESS_PARTICLE_KANA and len(surf) <= 3 and at_boundary:
                _mark_green(diff_arr, ts, te)
            elif (pos0 == '感動詞' or pos1 == 'フィラー') and len(surf) <= 4 and at_boundary:
                _mark_green(diff_arr, ts, te)
            elif tk in _HARMLESS_FILLER_KANA and len(surf) <= 4 and at_boundary and pos0 in ('感動詞', '副詞', '連体詞', '名詞'):
                _mark_green(diff_arr, ts, te)


def jp_similarity(bubble_jp, anime_jp):
    """حساب نسبة التشابه الصوتي والدلالي بين نص الفقاعة ونص الأنمي"""
    b_raw = normalize_jp_for_match(bubble_jp)
    a_raw = normalize_jp_for_match(anime_jp)
    if not b_raw or not a_raw:
        return 0.0

    b_kana = normalize_jp_kana(bubble_jp)
    a_kana = normalize_jp_kana(anime_jp)

    r_raw = SequenceMatcher(None, b_raw, a_raw).ratio()
    r_kana = SequenceMatcher(None, b_kana, a_kana).ratio() if (b_kana and a_kana) else 0.0
    base = max(r_raw, r_kana)

    if len(b_kana) >= 3 and (b_kana in a_kana or b_raw in a_raw):
        containment = min(0.92, 0.78 + 0.14 * (len(b_kana) / max(1, len(a_kana))))
        base = max(base, containment)
    elif b_kana and a_kana:
        m = SequenceMatcher(None, b_kana, a_kana).find_longest_match(0, len(b_kana), 0, len(a_kana))
        if m.size >= max(4, int(len(b_kana) * 0.75)):
            part_score = (m.size / max(1, len(b_kana))) * 0.85
            base = max(base, part_score)

    if base < 0.85:
        r_syn = _synonym_boosted_ratio(bubble_jp, anime_jp)
        if r_syn > base:
            base = r_syn

    return base


def full_span_similarity(bubble_jp, anime_jp):
    b_raw = normalize_jp_for_match(bubble_jp)
    a_raw = normalize_jp_for_match(anime_jp)
    if not b_raw or not a_raw:
        return 0.0
    b_kana = normalize_jp_kana(bubble_jp)
    a_kana = normalize_jp_kana(anime_jp)
    r_raw = SequenceMatcher(None, b_raw, a_raw).ratio()
    r_kana = SequenceMatcher(None, b_kana, a_kana).ratio() if (b_kana and a_kana) else 0.0
    best = max(r_raw, r_kana)
    if best < 0.85:
        r_syn = _synonym_boosted_ratio(bubble_jp, anime_jp)
        if r_syn > best:
            best = r_syn
    return best


_TXT_PAGE_HEADER_RE = re.compile(
    r'^\s*(?:[-=_*#~•\[\(【「〈《]+)?\s*'
    r'(?:'
    r'(?:الصفحة|صفحة|ص\.?)\s*[:：\-]?\s*([0-9٠-٩]+)'
    r'|(?:page|pg\.?|p\.?)\s*[:：\-]?\s*(\d+)'
    r'|(?:ページ)\s*[:：\-]?\s*([0-9０-９]+)'
    r'|([0-9０-９]+)\s*(?:ページ|頁)'
    r')'
    r'\s*(?:[-=_*#~•\]\)】」〉》]+)?\s*$',
    re.IGNORECASE
)


def _parse_plain_text_script(text, lang=None):
    """
    تحليل ملفات النص العادي (.txt) الموازية (مقسّمة بعناوين الصفحات أو سطرًا بسطر)
    وإنتاج عناصر متوافقة مع محرك المطابقة بتوقيتات افتراضية منظّمة.
    """
    raw_lines = text.splitlines()
    page_blocks = []  # list of (page_label, [line_str, ...])
    cur_page_label = None
    cur_lines = []
    has_page_headers = False

    for raw_line in raw_lines:
        line = raw_line.strip()
        if not line:
            continue
        if re.match(r'^[-=_*~•]{3,}$', line):
            continue
        m_page = _TXT_PAGE_HEADER_RE.match(line)
        if m_page:
            if cur_lines:
                page_blocks.append((cur_page_label, cur_lines))
                cur_lines = []
            has_page_headers = True
            cur_page_label = next((g for g in m_page.groups() if g), None)
            continue
        cur_lines.append(line)

    if cur_lines:
        page_blocks.append((cur_page_label, cur_lines))

    if not page_blocks:
        return []

    subs = []
    PAGE_SLOT_MS = 1_000_000
    for block_idx, (p_label, lines_in_page) in enumerate(page_blocks):
        base_ms = block_idx * PAGE_SLOT_MS if has_page_headers else 0
        for line_idx, content in enumerate(lines_in_page):
            if has_page_headers:
                s_ms = base_ms + line_idx * 10_000
                e_ms = s_ms + 5_000
                t_str = f"TXT P{p_label or (block_idx + 1)} #{line_idx + 1}"
            else:
                s_ms = len(subs) * 10_000
                e_ms = s_ms + 5_000
                t_str = f"TXT #{len(subs) + 1}"
            subs.append({
                'idx': len(subs),
                'num': str(len(subs) + 1),
                'start': s_ms,
                'end': e_ms,
                'time_str': t_str,
                'text': content,
                'is_plain_txt': True,
                'txt_page_block': block_idx if has_page_headers else -1,
                'txt_page_label': str(p_label) if p_label is not None else '',
                'txt_line_in_page': line_idx,
            })
    return subs


def _sync_parallel_txt_timings(jp_subs, ar_subs):
    """
    مزامنة التوقيتات الافتراضية لملفّي TXT موازيين (ياباني + عربي):
    - عند تطابق عدد الصفحات في الملفين، يُربط كل مقطع صفحة بنظيره بدقة 1:1 (أو تناسبيًا إن اختلف عدد أسطر صفحة واحدة فقط دون ترحيل الخطأ لبقية الصفحات).
    - عند غياب عناوين الصفحات أو اختلاف عددها، يُربط الملفان تسلسليًا 1:1 أو تناسبيًا.
    """
    if not jp_subs or not ar_subs:
        return jp_subs, ar_subs
    if not (jp_subs[0].get('is_plain_txt') and ar_subs[0].get('is_plain_txt')):
        return jp_subs, ar_subs

    jp_out = [dict(s) for s in jp_subs]
    ar_out = [dict(s) for s in ar_subs]

    jp_has_pages = any(s.get('txt_page_block', -1) >= 0 for s in jp_out)
    ar_has_pages = any(s.get('txt_page_block', -1) >= 0 for s in ar_out)

    if jp_has_pages and ar_has_pages:
        jp_blocks = {}
        for s in jp_out:
            jp_blocks.setdefault(s.get('txt_page_block', 0), []).append(s)
        ar_blocks = {}
        for s in ar_out:
            ar_blocks.setdefault(s.get('txt_page_block', 0), []).append(s)

        jp_keys = sorted(jp_blocks.keys())
        ar_keys = sorted(ar_blocks.keys())
        if len(jp_keys) == len(ar_keys) and len(jp_keys) > 0:
            PAGE_SLOT_MS = 1_000_000
            PROP_SLOT_MS = 500_000
            for pos, (jk, ak) in enumerate(zip(jp_keys, ar_keys)):
                j_list = jp_blocks[jk]
                a_list = ar_blocks[ak]
                base = pos * PAGE_SLOT_MS
                if len(j_list) == len(a_list):
                    for k, item in enumerate(j_list):
                        item['start'] = base + k * 10_000
                        item['end'] = item['start'] + 5_000
                    for k, item in enumerate(a_list):
                        item['start'] = base + k * 10_000
                        item['end'] = item['start'] + 5_000
                else:
                    nj = max(1, len(j_list))
                    na = max(1, len(a_list))
                    step_j = PROP_SLOT_MS / float(nj)
                    step_a = PROP_SLOT_MS / float(na)
                    pad_j = min(100.0, step_j * 0.1)
                    pad_a = min(100.0, step_a * 0.1)
                    for k, item in enumerate(j_list):
                        item['start'] = int(base + k * step_j + pad_j)
                        item['end'] = max(item['start'] + 500, int(base + (k + 1) * step_j - pad_j))
                    for k, item in enumerate(a_list):
                        item['start'] = int(base + k * step_a + pad_a)
                        item['end'] = max(item['start'] + 500, int(base + (k + 1) * step_a - pad_a))
            return jp_out, ar_out

    # بديل تسلسلي عندما لا تتوفر عناوين صفحات متطابقة في الملفين
    if len(jp_out) == len(ar_out):
        for k, item in enumerate(jp_out):
            item['start'] = k * 10_000
            item['end'] = item['start'] + 5_000
        for k, item in enumerate(ar_out):
            item['start'] = k * 10_000
            item['end'] = item['start'] + 5_000
    else:
        total_ms = max(len(jp_out), len(ar_out)) * 10_000
        step_j = total_ms / float(len(jp_out))
        step_a = total_ms / float(len(ar_out))
        pad_j = min(100.0, step_j * 0.1)
        pad_a = min(100.0, step_a * 0.1)
        for k, item in enumerate(jp_out):
            item['start'] = int(k * step_j + pad_j)
            item['end'] = max(item['start'] + 500, int((k + 1) * step_j - pad_j))
        for k, item in enumerate(ar_out):
            item['start'] = int(k * step_a + pad_a)
            item['end'] = max(item['start'] + 500, int((k + 1) * step_a - pad_a))
    return jp_out, ar_out


_ASS_ARABIC_CHAR_RE = re.compile(r'[\u0600-\u06FF]')
_ASS_BIDI_MARK_RE = re.compile(r'[\u202b\u202e\u2067\u200f]')
_ASS_VISUAL_LTR_LEAD_RE = re.compile(r'^([!؟?\.\…\:\،\؛]+)(?=\s*[\u0600-\u06FF«"\'،\؛])')


def _detect_ass_visual_rtl_mode(texts):
    """اكتشاف ما إذا كان ملف ASS العربي يستخدم الترتيب البصري (LTR) لوضع علامات الترقيم في بداية السطر."""
    if not texts:
        return False
    lead_hits = 0
    trail_hits = 0
    for txt in texts:
        for raw_ln in (txt or '').splitlines():
            ln = raw_ln.strip()
            if not ln or not _ASS_ARABIC_CHAR_RE.search(ln) or _ASS_BIDI_MARK_RE.search(ln):
                continue
            check = ln[1:].lstrip() if (ln.startswith('«') and ln[1:].count('«') > ln[1:].count('»')) else ln
            if _ASS_VISUAL_LTR_LEAD_RE.match(check):
                lead_hits += 1
            elif re.search(r'[!؟?\.\…\:\،\؛]+$', ln):
                trail_hits += 1
    return lead_hits >= 3 and lead_hits >= max(3, int(0.25 * (lead_hits + trail_hits)))


def fix_ass_visual_rtl_arabic_line(line):
    """تحويل السطر العربي ذي الترقيم البصري (Aegisub visual-LTR) إلى ترتيبه المنطقي الصحيح."""
    if not line or not _ASS_ARABIC_CHAR_RE.search(line) or _ASS_BIDI_MARK_RE.search(line):
        return line
    s = line.strip()
    if not s:
        return line

    close_guillemet = False
    if s.startswith('«'):
        tail = s[1:]
        if tail.count('«') > tail.count('»'):
            close_guillemet = True
            s = tail

    m = _ASS_VISUAL_LTR_LEAD_RE.match(s)
    if not m and not close_guillemet:
        return line

    lead_punct = m.group(1) if m else ''
    rest = (s[m.end():] if m else s).strip()
    if not rest:
        return line

    # في الترتيب البصري، تُعكس سلسلة علامات الترقيم الختامية (مثل "!..." ← "...!")
    fixed_punct = lead_punct[::-1]
    if close_guillemet:
        return f"{rest}»{fixed_punct}"
    return f"{rest}{fixed_punct}"


def fix_ass_visual_rtl_arabic_text(text):
    """إصلاح علامات الترقيم المعكوسة بصريًّا في نص عربي متعدد الأسطر مستخرج من ملف ASS."""
    if not text:
        return text
    return '\n'.join(fix_ass_visual_rtl_arabic_line(ln) for ln in text.splitlines())


def _interval_overlap_ms(jp_intervals, ar_intervals, shift_ms):
    """حساب مجموع التداخل الزمني (مللي ثانية) بعد إزاحة التوقيت العربي بمقدار -shift_ms."""
    total = 0
    j_idx = 0
    n_j = len(jp_intervals)
    for a_s, a_e in ar_intervals:
        s = a_s - shift_ms
        e = a_e - shift_ms
        if e <= 0:
            continue
        while j_idx < n_j and jp_intervals[j_idx][1] <= s:
            j_idx += 1
        k = j_idx
        while k < n_j and jp_intervals[k][0] < e:
            ov = min(e, jp_intervals[k][1]) - max(s, jp_intervals[k][0])
            if ov > 0:
                total += ov
            k += 1
    return total


def _fft_best_shift(jp_intervals, ar_intervals, bin_ms=100, center_shift_ms=0, half_window_ms=180_000):
    """إيجاد أفضل إزاحة زمنية عبر الارتباط المتبادل (FFT) لمتجهات النشاط الحواري."""
    if not jp_intervals or not ar_intervals:
        return 0, 0.0, 0.0, 0.0
    max_t = max(
        max(e for _, e in jp_intervals),
        max(e for _, e in ar_intervals),
    ) + 5000
    n_bins = int(max_t // bin_ms) + 2
    if n_bins < 8:
        return 0, 0.0, 0.0, 0.0

    j_vec = np.zeros(n_bins, dtype=np.float32)
    a_vec = np.zeros(n_bins, dtype=np.float32)
    for s, e in jp_intervals:
        i1 = max(0, int(s // bin_ms))
        i2 = min(n_bins, max(i1 + 1, int(e // bin_ms) + 1))
        j_vec[i1:i2] = 1.0
    for s, e in ar_intervals:
        i1 = max(0, int(s // bin_ms))
        i2 = min(n_bins, max(i1 + 1, int(e // bin_ms) + 1))
        a_vec[i1:i2] = 1.0

    j_std = float(np.std(j_vec))
    a_std = float(np.std(a_vec))
    if j_std < 1e-6 or a_std < 1e-6:
        return 0, 0.0, 0.0, 0.0

    j_c = (j_vec - float(np.mean(j_vec))) / j_std
    a_c = (a_vec - float(np.mean(a_vec))) / a_std
    norm = float(n_bins)

    n_fft = 1 << (2 * n_bins - 1).bit_length()
    cc = np.fft.irfft(np.fft.rfft(a_c, n_fft) * np.conj(np.fft.rfft(j_c, n_fft)), n_fft) / norm

    min_lag = int(round((center_shift_ms - half_window_ms) / float(bin_ms)))
    max_lag = int(round((center_shift_ms + half_window_ms) / float(bin_ms)))
    min_lag = max(-(n_bins - 2), min_lag)
    max_lag = min(n_bins - 2, max_lag)
    if min_lag > max_lag:
        return 0, 0.0, 0.0, 0.0

    lags = np.arange(min_lag, max_lag + 1)
    vals = cc[lags % n_fft]
    best_pos = int(np.argmax(vals))
    best_lag = int(lags[best_pos])
    best_r = float(vals[best_pos])

    zero_lag = int(round(center_shift_ms / float(bin_ms)))
    zero_r = float(cc[zero_lag % n_fft])

    med = float(np.median(vals))
    mad = float(np.median(np.abs(vals - med)))
    sigma = max(1e-6, 1.4826 * mad)
    z_score = (best_r - med) / sigma

    shift_ms = best_lag * bin_ms
    # تنقيح دقيق ضمن ±300 مللي ثانية بخطوة 25 مللي ثانية عبر التداخل الفعلي
    fine_best_s = shift_ms
    fine_best_ov = _interval_overlap_ms(jp_intervals, ar_intervals, shift_ms)
    for d in range(-300, 301, 25):
        if d == 0:
            continue
        cand_s = shift_ms + d
        ov = _interval_overlap_ms(jp_intervals, ar_intervals, cand_s)
        if ov > fine_best_ov:
            fine_best_ov = ov
            fine_best_s = cand_s

    return int(fine_best_s), best_r, zero_r, float(z_score)


def _split_ar_into_acts(ar_subs, min_gap_ms=20_000):
    """تقسيم سطور الترجمة العربية عند الفجوات الزمنية الكبيرة (مقدمة / جسم الحلقة / ما بعد النهاية)."""
    if not ar_subs:
        return []
    ordered = sorted(range(len(ar_subs)), key=lambda idx: (ar_subs[idx]['start'], ar_subs[idx]['end']))
    acts = []
    cur = [ordered[0]]
    prev_end = ar_subs[ordered[0]]['end']
    for idx in ordered[1:]:
        s = ar_subs[idx]['start']
        e = ar_subs[idx]['end']
        if s - prev_end >= min_gap_ms:
            acts.append(cur)
            cur = [idx]
            prev_end = e
        else:
            cur.append(idx)
            if e > prev_end:
                prev_end = e
    if cur:
        acts.append(cur)
    return acts


def sync_jp_ar_subtitles(jp_subs, ar_subs):
    """
    مزامنة توقيتات ملف الترجمة العربي تلقائيًّا مع ملف الترجمة الياباني (عبر FFT + تنقيح المقاطع).
    يعيد: (قائمة ar_subs المزامَنة بنسخة جديدة، مقدار الإزاحة العامة المطبّقة بالمللي ثانية).
    """
    if not jp_subs or not ar_subs:
        return ar_subs, 0
    if jp_subs[0].get('is_plain_txt') or ar_subs[0].get('is_plain_txt'):
        return ar_subs, 0

    dlg_indices = [idx for idx, a in enumerate(ar_subs) if not a.get('is_namecard')]
    dlg_ar = [ar_subs[idx] for idx in dlg_indices]
    jp_intervals = sorted(
        [(int(s['start']), int(s['end'])) for s in jp_subs if normalize_jp_for_match(s.get('text', '')) and s.get('end', 0) > s.get('start', 0)],
        key=lambda x: (x[0], x[1])
    )
    ar_all_intervals = sorted(
        [(int(a['start']), int(a['end'])) for a in dlg_ar if a.get('end', 0) > a.get('start', 0)],
        key=lambda x: (x[0], x[1])
    )
    if len(jp_intervals) < 5 or len(ar_all_intervals) < 5:
        return ar_subs, 0

    global_shift, best_r, zero_r, z_score = _fft_best_shift(
        jp_intervals, ar_all_intervals, bin_ms=100, center_shift_ms=0, half_window_ms=180_000
    )
    if abs(global_shift) >= 300 and z_score >= 4.0 and best_r >= zero_r + 0.03:
        applied_global = int(global_shift)
    else:
        applied_global = 0

    # تقسيم المقاطع عند الصمت الطويل، ثم فحص المقاطع الطويلة بحثًا عن فاصل إعلاني مختلف الإزاحة
    raw_acts = _split_ar_into_acts(dlg_ar, min_gap_ms=20_000)
    acts = []
    for act in raw_acts:
        if len(act) >= 40:
            t_start = dlg_ar[act[0]]['start']
            t_end = max(dlg_ar[i]['end'] for i in act)
            if t_end - t_start >= 300_000:
                mid = len(act) // 2
                iv_1 = [(int(dlg_ar[i]['start']), int(dlg_ar[i]['end'])) for i in act[:mid]]
                iv_2 = [(int(dlg_ar[i]['start']), int(dlg_ar[i]['end'])) for i in act[mid:]]
                s1, _, _, z1 = _fft_best_shift(jp_intervals, iv_1, bin_ms=100, center_shift_ms=applied_global, half_window_ms=30_000)
                s2, _, _, z2 = _fft_best_shift(jp_intervals, iv_2, bin_ms=100, center_shift_ms=applied_global, half_window_ms=30_000)
                if z1 >= 4.0 and z2 >= 4.0 and abs(s1 - s2) >= 1500:
                    lo = int(len(act) * 0.30)
                    hi = int(len(act) * 0.70)
                    best_cut = mid
                    best_gap = -1
                    for k in range(max(1, lo), min(len(act), hi)):
                        gap = dlg_ar[act[k]]['start'] - dlg_ar[act[k - 1]]['end']
                        if gap > best_gap:
                            best_gap = gap
                            best_cut = k
                    acts.append(act[:best_cut])
                    acts.append(act[best_cut:])
                    continue
        acts.append(act)

    # حساب الإزاحة الأنسب لكل مقطع
    shifts_by_idx = {}
    for act in acts:
        act_shift = applied_global
        if len(act) >= 4:
            act_iv = sorted(
                [(int(dlg_ar[i]['start']), int(dlg_ar[i]['end'])) for i in act if dlg_ar[i].get('end', 0) > dlg_ar[i].get('start', 0)],
                key=lambda x: (x[0], x[1])
            )
            act_dur = (act_iv[-1][1] - act_iv[0][0]) if act_iv else 0
            if act_iv:
                base_ov = _interval_overlap_ms(jp_intervals, act_iv, applied_global)
                candidates = [
                    _fft_best_shift(jp_intervals, act_iv, bin_ms=100, center_shift_ms=applied_global, half_window_ms=45_000)
                ]
                if act_iv[0][0] < 45_000 and act_dur < 45_000 and abs(applied_global) >= 1000:
                    candidates.append(
                        _fft_best_shift(jp_intervals, act_iv, bin_ms=100, center_shift_ms=0, half_window_ms=15_000)
                    )
                best_cand_shift = act_shift
                best_cand_ov = base_ov
                for cand_s, _, _, cand_z in candidates:
                    if cand_z < 3.5 or abs(cand_s - applied_global) < 300:
                        continue
                    cand_ov = _interval_overlap_ms(jp_intervals, act_iv, cand_s)
                    if cand_ov > best_cand_ov and (base_ov == 0 or cand_ov >= base_ov * 1.15):
                        best_cand_ov = cand_ov
                        best_cand_shift = int(cand_s)
                act_shift = best_cand_shift
        for i in act:
            shifts_by_idx[dlg_indices[i]] = act_shift

    if not any(v != 0 for v in shifts_by_idx.values()):
        return ar_subs, 0

    synced = []
    for i, a in enumerate(ar_subs):
        if a.get('is_namecard'):
            a_mid = (int(a['start']) + int(a['end'])) / 2.0
            nearest_idx = min(
                dlg_indices,
                key=lambda di: abs(((int(ar_subs[di]['start']) + int(ar_subs[di]['end'])) / 2.0) - a_mid),
            ) if dlg_indices else None
            sh = shifts_by_idx.get(nearest_idx, applied_global) if nearest_idx is not None else applied_global
        else:
            sh = shifts_by_idx.get(i, applied_global)
        na = dict(a)
        if sh != 0:
            ns = max(0, int(a['start']) - sh)
            ne = max(ns + 1, int(a['end']) - sh)
            na['start'] = ns
            na['end'] = ne
        synced.append(na)
    return synced, applied_global


_AR_INDIC_TO_ASCII = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
_OCR_AGE_FIX = str.maketrans('OoIlBbSsZzGg０１２３４５６７８９', '0011885522660123456789')


def _extract_ar_card_age(text):
    """استخراج عمر الشخصية من بطاقات التعريف العربية (مثل (26) أو 26 عامًا)."""
    if not text:
        return None
    t = str(text).translate(_AR_INDIC_TO_ASCII)
    m = re.search(r'[（\(\[]\s*(\d{1,2})\s*[）\)\]]', t)
    if not m:
        m = re.search(r'(?:^|\s)(\d{1,2})\s*(?:عامًا|عاما|عام|سنة|سنوات)(?:\s|$|[،\.])', t)
    if not m:
        return None
    try:
        age = int(m.group(1))
        return age if 1 <= age <= 120 else None
    except ValueError:
        return None


def _extract_manga_card_age(text):
    """استخراج عمر الشخصية من فقاعات التعريف في المانغا مع تصحيح لبس OCR (مثل (3B) ← 38)."""
    if not text or len(text.strip()) < 4:
        return None
    for m in re.finditer(r'[（\(]\s*([0-9０-９OoIlBbSsZzGg]{1,2})\s*[）\)]', str(text)):
        raw_g = m.group(1)
        if not re.search(r'[0-9０-９]', raw_g):
            continue
        fixed = raw_g.translate(_OCR_AGE_FIX)
        if fixed.isdigit():
            age = int(fixed)
            if 1 <= age <= 120:
                return age
    return None


def _fix_ass_visual_rtl_namecard_text(text, visual_rtl):
    """تصحيح ترتيب بطاقات التعريف العربية (مثال: (26) روبرت تيلر ← روبرت تيلر (26))."""
    if not text:
        return text
    t = fix_ass_visual_rtl_arabic_text(text) if visual_rtl else text
    if not visual_rtl:
        return t
    out_lines = []
    for ln in t.splitlines():
        s = ln.strip()
        m = re.match(r'^[\(（]\s*([0-9٠-٩]{1,2})\s*[\)）]\s+(.+)$', s)
        if m:
            out_lines.append(f"{m.group(2).strip()} ({m.group(1)})")
        else:
            out_lines.append(ln)
    return '\n'.join(out_lines)


def _card_name_tiebreak(manga_jp, ar_text):
    """ترجيح تطابق بطاقة الشخصية عند تطابق العمر والزمن (مثل التوأم أو تشابه لفظ الاسم)."""
    score = 0.0
    m_elder = any(k in manga_jp for k in ('姉', '長女', '長男', '兄', '一番上'))
    a_elder = any(k in ar_text for k in ('بكر', 'بِكر', 'الكبرى', 'الأكبر', 'أكبر'))
    m_young = any(k in manga_jp for k in ('妹', '次女', '次男', '三女', '三男', '弟', '末'))
    a_young = any(k in ar_text for k in ('عنقود', 'عُنقود', 'الصغرى', 'الأصغر', 'أصغر', 'ثاني', 'ثالث'))
    if m_elder and a_elder:
        score += 50.0
    if m_young and a_young:
        score += 50.0

    # مقارنة تقريبية بين هيكل الأحرف الساكنة في الاسم الياباني (قبل العمر) والسطر الأول العربي
    jp_name = re.split(r'[（\(]', manga_jp, maxsplit=1)[0].strip()
    ar_first = (ar_text.splitlines()[0] if ar_text else '').strip()
    ar_first = re.sub(r'[\u064b-\u065f\u0670\(\)（）\[\]0-9٠-٩\s・]+', '', ar_first)
    jp_skel = ''
    if jp_name:
        if _KKS is not None:
            try:
                jp_rom = ''.join(x.get('hepburn', '') for x in _KKS.convert(jp_name)).lower()
            except Exception:
                jp_rom = to_hiragana(jp_name)
        else:
            jp_rom = to_hiragana(jp_name)
        jp_skel = re.sub(r'[aeiou\s・\-_\.]+', '', jp_rom)
    ar_map = {
        'ر': 'r', 'ب': 'b', 'ت': 't', 'ط': 't', 'ة': 't', 'ك': 'k', 'ق': 'k', 'د': 'd', 'ض': 'd',
        'س': 's', 'ص': 's', 'ش': 'sh', 'م': 'm', 'ن': 'n', 'ي': 'y', 'ى': 'y', 'و': 'w',
        'ه': 'h', 'ح': 'h', 'ف': 'f', 'ل': 'l', 'ج': 'j', 'ز': 'z', 'ذ': 'z', 'ظ': 'z',
        'پ': 'p', 'غ': 'g', 'ڠ': 'g', 'گ': 'g', 'چ': 'ch',
    }
    ar_skel = ''.join(ar_map.get(ch, '') for ch in ar_first)
    if jp_skel and ar_skel:
        score += SequenceMatcher(None, jp_skel, ar_skel).ratio() * 30.0
    return score


MULTI_SUB_SEP = " | "


def split_subtitle_paths(path_spec):
    """تفكيك حقل مسار الترجمة إلى قائمة مسارات مرتّبة (يدعم ملفًّا واحدًا أو عدة ملفات مفصولة بـ |)."""
    if not path_spec:
        return []
    if isinstance(path_spec, (list, tuple)):
        raw_items = [str(p or "").strip() for p in path_spec]
    else:
        raw = str(path_spec).strip()
        if not raw:
            return []
        if os.path.exists(raw):
            return [raw]
        raw_items = [seg.strip() for seg in re.split(r'\s*\|\s*|\r?\n+', raw)]
    out = []
    seen = set()
    for p in raw_items:
        if not p:
            continue
        key = os.path.normpath(p)
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def join_subtitle_paths(paths):
    """دمج عدة مسارات لملفات ترجمة في سلسلة واحدة مرتّبة بلا تكرار."""
    return MULTI_SUB_SEP.join(split_subtitle_paths(paths))


def parse_subtitle_file(path, lang=None):
    """
    تحليل ملف ترجمة واحد أو عدة ملفات متتابعة (SRT / ASS / SSA / TXT) مع دمج التوقيتات بتسلسل زمني واضح
    وتصفية الملاحظات والتعريفات والشعارات تلقائيًّا.
    """
    paths = split_subtitle_paths(path)
    if not paths:
        return []
    if len(paths) == 1:
        return _parse_single_subtitle_file(paths[0], lang=lang)

    merged = []
    for ep_idx, single_p in enumerate(paths):
        part = _parse_single_subtitle_file(single_p, lang=lang)
        ep_offset_ms = ep_idx * 7_200_000
        src_name = os.path.basename(single_p)
        for entry in part:
            item = dict(entry)
            if isinstance(item.get('start'), (int, float)):
                item['start'] = int(item['start']) + ep_offset_ms
            if isinstance(item.get('end'), (int, float)):
                item['end'] = int(item['end']) + ep_offset_ms
            item['idx'] = len(merged)
            item['episode_idx'] = ep_idx
            item['source_file'] = src_name
            merged.append(item)
    return merged


def _parse_single_subtitle_file(path, lang=None):
    """
    تحليل ملف ترجمة واحد بصيغتي SRT و ASS/SSA واستخراج الأسطر الحوارية مع توقيتها بالمللي ثانية
    وتصفية الملاحظات والتعريفات والشعارات تلقائيًا.
    """
    if not path or not os.path.exists(path):
        return []
    with open(path, 'r', encoding='utf-8-sig', errors='ignore') as f:
        text = f.read()

    ext = os.path.splitext(path)[1].lower()
    subs = []

    # دعم صيغة ASS / SSA
    if ext in ('.ass', '.ssa') or '[Events]' in text:
        in_events = False
        format_cols = ['layer', 'start', 'end', 'style', 'name', 'marginl', 'marginr', 'marginv', 'effect', 'text']
        skip_styles = (
            'sign', 'credit', 'note', 'title', 'karaoke', 'kara', 'logo', 'romaji',
            '[rom', 'rom]', '[artr]', '[tr]', 'lyric', 'song', 'insert', 'kanji',
            'furigana', 'namecard', 'preview', 'next hint', "don'tmiss", 'eyecatch',
            'caption', 'ملاحظات', 'شعار', 'شارة', 'أغنية', 'كاريوكي',
        )
        card_styles = (
            'namecard', 'sign', 'caption', 'card', 'typeset',
            'بطاقة', 'شخصي', 'تعريف', 'محاكاة',
        )
        hard_skip_styles = (
            'credit', 'note', 'karaoke', 'kara', 'logo', 'romaji',
            '[rom', 'rom]', '[artr]', '[tr]', 'lyric', 'song', 'insert', 'kanji',
            'furigana', 'preview', 'next hint', "don'tmiss", 'eyecatch',
            'ملاحظات', 'شعار', 'شارة', 'أغنية', 'كاريوكي',
        )
        skip_op_ed_re = re.compile(r'\b(?:op|ed)\b', re.IGNORECASE)
        skip_effect_re = re.compile(r'karaoke|fx|template|text_shake|syl|code|furigana', re.IGNORECASE)
        vector_tag_re = re.compile(r'\{[^}]*\\p[1-9]')
        karaoke_tag_re = re.compile(r'\\(?:k|kf|ko|K)\d')
        namecards = []

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if line.lower().startswith('[events]'):
                in_events = True
                continue
            if in_events and line.startswith('[') and line.endswith(']'):
                break
            if in_events and line.lower().startswith('format:'):
                cols = [c.strip().lower() for c in line.split(':', 1)[1].split(',')]
                if cols:
                    format_cols = cols
                continue
            if in_events and line.lower().startswith('dialogue:'):
                payload = line.split(':', 1)[1].lstrip()
                parts = payload.split(',', len(format_cols) - 1)
                if len(parts) < len(format_cols):
                    continue
                row = dict(zip(format_cols, parts))
                style_name = row.get('style', '').strip().lower()
                effect_val = row.get('effect', '').strip()
                content = row.get('text', '').strip()
                if vector_tag_re.search(content) or karaoke_tag_re.search(content):
                    continue
                if effect_val and skip_effect_re.search(effect_val):
                    continue
                if skip_op_ed_re.search(style_name) or any(sk in style_name for sk in hard_skip_styles):
                    continue

                is_style_skip = any(sk in style_name for sk in skip_styles)
                is_pos_skip = bool(re.search(r'\{\\an9|\\fnHacen Casablanca|\\pos\(|\\move\(', content))
                if is_style_skip or is_pos_skip:
                    if lang != 'jp' and (any(cs in style_name for cs in card_styles) or is_pos_skip):
                        nc_clean = re.sub(r'\{[^\}]*\}', '', content)
                        nc_clean = nc_clean.replace('\\N', '\n').replace('\\n', '\n').replace('\\h', ' ').strip()
                        card_age = _extract_ar_card_age(nc_clean)
                        if card_age is not None and _ASS_ARABIC_CHAR_RE.search(nc_clean):
                            m_s = re.match(r'(\d+):(\d+):(\d+)[\.\,](\d+)', row.get('start', '').strip())
                            m_e = re.match(r'(\d+):(\d+):(\d+)[\.\,](\d+)', row.get('end', '').strip())
                            if m_s and m_e:
                                ms_mul_s = 10 if len(m_s.group(4)) == 2 else (1 if len(m_s.group(4)) == 3 else 100)
                                ms_mul_e = 10 if len(m_e.group(4)) == 2 else (1 if len(m_e.group(4)) == 3 else 100)
                                s_ms = int(m_s.group(1))*3600000 + int(m_s.group(2))*60000 + int(m_s.group(3))*1000 + int(m_s.group(4))*ms_mul_s
                                e_ms = int(m_e.group(1))*3600000 + int(m_e.group(2))*60000 + int(m_e.group(3))*1000 + int(m_e.group(4))*ms_mul_e
                                m_pos_x = re.search(r'\\pos\(\s*([0-9\.]+)\s*,', content)
                                namecards.append({
                                    'idx': 0,
                                    'num': '0',
                                    'start': s_ms,
                                    'end': e_ms,
                                    'time_str': f"{row.get('start', '')} --> {row.get('end', '')}",
                                    'text': nc_clean,
                                    'is_namecard': True,
                                    'card_age': card_age,
                                    'card_x': float(m_pos_x.group(1)) if m_pos_x else None,
                                })
                    continue

                content_clean = re.sub(r'\{[^\}]*\}', '', content)
                content_clean = content_clean.replace('\\N', '\n').replace('\\n', '\n').replace('\\h', ' ').strip()
                if not content_clean:
                    continue
                m_s = re.match(r'(\d+):(\d+):(\d+)[\.\,](\d+)', row.get('start', '').strip())
                m_e = re.match(r'(\d+):(\d+):(\d+)[\.\,](\d+)', row.get('end', '').strip())
                if m_s and m_e:
                    ms_mul_s = 10 if len(m_s.group(4)) == 2 else (1 if len(m_s.group(4)) == 3 else 100)
                    ms_mul_e = 10 if len(m_e.group(4)) == 2 else (1 if len(m_e.group(4)) == 3 else 100)
                    s_ms = int(m_s.group(1))*3600000 + int(m_s.group(2))*60000 + int(m_s.group(3))*1000 + int(m_s.group(4))*ms_mul_s
                    e_ms = int(m_e.group(1))*3600000 + int(m_e.group(2))*60000 + int(m_e.group(3))*1000 + int(m_e.group(4))*ms_mul_e
                    subs.append({
                        'idx': len(subs),
                        'num': str(len(subs) + 1),
                        'start': s_ms,
                        'end': e_ms,
                        'time_str': f"{row.get('start', '')} --> {row.get('end', '')}",
                        'text': content_clean
                    })
        if subs or namecards:
            visual_rtl = _detect_ass_visual_rtl_mode([s['text'] for s in subs]) if subs else False
            if visual_rtl:
                for s in subs:
                    s['text'] = fix_ass_visual_rtl_arabic_text(s['text'])
            subs.sort(key=lambda s: (s['start'], s['end']))
            # دمج الأسطر المتتالية المتطابقة تمامًا (مثل تأثيرات \clip المتكررة)
            merged_subs = []
            for s in subs:
                if (
                    merged_subs
                    and merged_subs[-1]['text'] == s['text']
                    and s['start'] <= merged_subs[-1]['end'] + 150
                ):
                    merged_subs[-1]['end'] = max(merged_subs[-1]['end'], s['end'])
                else:
                    merged_subs.append(s)

            if namecards:
                for nc in namecards:
                    nc['text'] = _fix_ass_visual_rtl_namecard_text(nc['text'], visual_rtl)
                namecards.sort(key=lambda nc: (nc['start'], nc['end']))
                merged_nc = []
                for nc in namecards:
                    if (
                        merged_nc
                        and merged_nc[-1]['text'] == nc['text']
                        and nc['start'] <= merged_nc[-1]['end'] + 500
                    ):
                        merged_nc[-1]['end'] = max(merged_nc[-1]['end'], nc['end'])
                    else:
                        merged_nc.append(nc)
                merged_subs.extend(merged_nc)

            for idx_m, s in enumerate(merged_subs):
                s['idx'] = idx_m
                s['num'] = str(idx_m + 1)
            return merged_subs

    # دعم صيغة SRT القياسية
    blocks = re.split(r'\n\s*\n', text.strip())
    for b in blocks:
        lines = [l.strip() for l in b.strip().splitlines() if l.strip()]
        if len(lines) < 2:
            continue
        time_line_idx = -1
        for i, l in enumerate(lines):
            if '-->' in l:
                time_line_idx = i
                break
        if time_line_idx == -1:
            continue
        num = lines[0] if time_line_idx > 0 else str(len(subs) + 1)
        times = lines[time_line_idx]
        content = '\n'.join(lines[time_line_idx + 1:])
        if re.search(r'\{\\an9|\\fnHacen Casablanca', content):
            continue
        has_style_tag = bool(re.search(r'<font\s+color=|\{\\an[789]', content))
        content_clean = re.sub(r'\{[^\}]*\}', '', content)
        content_clean = re.sub(r'<[^>]*>', '', content_clean).strip()
        if not content_clean:
            continue
        if has_style_tag and re.match(
            r'^(?:ملاحظة|معلومة|تنويه|ملخص\s+الجرائد|ترجمة|توقيت|محاكاة|إنتاج|تنسيق)\s*(?:\(\d+\))?\s*[:：]',
            content_clean
        ):
            continue
        m = re.match(r'(\d+):(\d+):(\d+)[,\.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,\.](\d+)', times)
        if m:
            s_ms = int(m.group(1))*3600000 + int(m.group(2))*60000 + int(m.group(3))*1000 + int(m.group(4))
            e_ms = int(m.group(5))*3600000 + int(m.group(6))*60000 + int(m.group(7))*1000 + int(m.group(8))
            subs.append({
                'idx': len(subs),
                'num': num,
                'start': s_ms,
                'end': e_ms,
                'time_str': times,
                'text': content_clean
            })

    if subs:
        return subs

    # دعم ملفات النص العادي (.txt) بدون طوابع زمنية
    if ext == '.txt' or (not subs and text.strip()):
        return _parse_plain_text_script(text, lang=lang)

    return subs


def split_jp_by_bubbles(anime_jp, bubble_jps):
    """تقسيم النص الياباني للحلقة على عدة فقاعات مانغا متتالية وفق أفضل نقطة قطع"""
    s = re.sub(r'\s*/\s*', ' ', anime_jp).strip()
    n = len(bubble_jps)
    if n <= 1 or not s:
        return [s]

    if n == 2:
        b1, b2 = bubble_jps[0], bubble_jps[1]
        b1_k = normalize_jp_kana(b1)
        b2_k = normalize_jp_kana(b2)
        best_pos = max(1, len(s) // 2)
        best_score = -1e9
        for pos in range(1, len(s)):
            left = s[:pos].strip()
            right = s[pos:].strip()
            if not left or not right:
                continue
            l_k = normalize_jp_kana(left)
            r_k = normalize_jp_kana(right)
            sc1 = SequenceMatcher(None, b1_k, l_k).ratio() if (b1_k and l_k) else 0.0
            sc2 = SequenceMatcher(None, b2_k, r_k).ratio() if (b2_k and r_k) else 0.0
            bonus = 0.35 if (s[pos - 1] in ' 　、。！？…—' or s[pos] in ' 　') else 0.0
            if len(b2_k) >= 2 and r_k.startswith(b2_k[:2]):
                bonus += 0.12
            if len(b1_k) >= 2 and l_k.endswith(b1_k[-2:]):
                bonus += 0.12
            tot = sc1 + sc2 + bonus
            if tot > best_score:
                best_score = tot
                best_pos = pos
        return [s[:best_pos].strip(), s[best_pos:].strip()]

    first_two = split_jp_by_bubbles(s, [bubble_jps[0], ''.join(bubble_jps[1:])])
    return [first_two[0]] + split_jp_by_bubbles(first_two[1], bubble_jps[1:])


def split_arabic_proportionally(ar_text, weights):
    """تقسيم الترجمة العربية الموحدة على عدة فقاعات مع احترام شرطات الحوار وعلامات الترقيم"""
    n = len(weights)
    if n <= 1 or not ar_text.strip():
        return [ar_text]

    lines = [l.strip() for l in ar_text.splitlines() if l.strip()]
    dash_lines = [re.sub(r'^[\-\–\—•]\s*', '', l).strip() for l in lines if re.match(r'^[\-\–\—•]', l)]
    if len(dash_lines) == n:
        return dash_lines

    flat = re.sub(r'^[\-\–\—•]\s*', '', ' '.join(lines)).strip()
    total_w = float(sum(weights)) or 1.0

    if n == 2:
        target_ratio = weights[0] / total_w
        target_char = int(round(len(flat) * target_ratio))
        min_frac = max(0.05, min(0.18, target_ratio * 0.5))
        max_frac = min(0.95, max(0.82, 1.0 - (1.0 - target_ratio) * 0.5))

        punct_candidates = []
        for m in re.finditer(r'[،!؟\.\؛…]+\s+', flat):
            split_pos = m.end()
            if min_frac * len(flat) <= split_pos <= max_frac * len(flat):
                dist = abs(split_pos - target_char)
                if dist <= 0.48 * len(flat):
                    punct_candidates.append((dist, split_pos))
        if punct_candidates:
            punct_candidates.sort(key=lambda x: x[0])
            best_pos = punct_candidates[0][1]
            return [flat[:best_pos].strip(), flat[best_pos:].strip()]

        space_candidates = []
        for m in re.finditer(r'\s+', flat):
            split_pos = m.start()
            if 0.05 * len(flat) <= split_pos <= 0.95 * len(flat):
                space_candidates.append((abs(split_pos - target_char), split_pos, m.end()))
        if space_candidates:
            space_candidates.sort(key=lambda x: x[0])
            _, s_start, s_end = space_candidates[0]
            return [flat[:s_start].strip(), flat[s_end:].strip()]

        w_clean = re.sub(r'[^\w\u0600-\u06FF]', '', flat)
        if len(w_clean) >= 2:
            return [w_clean[0] + 'ـ...', flat]
        return [flat, '']

    first_two = split_arabic_proportionally(flat, [weights[0], sum(weights[1:])])
    return [first_two[0]] + split_arabic_proportionally(first_two[1], weights[1:])


def build_phonetic_map(text):
    """بناء خريطة القراءة الصوتية لكل حرف في النص الياباني لتحديد الفوارق الحقيقية فقط"""
    if not text or _KKS is None or jaconv is None:
        return text or '', [(i, i + 1) for i in range(len(text or ''))]

    special_patterns = [
        (r'1人|１人|一人', 'ひとり'),
        (r'2人|２人|二人', 'ふたり'),
        (r'1杯|１杯|一杯', 'いっぱい'),
        (r'1本|１本|一本', 'いっぽん'),
        (r'2階|２階|二階', 'にかい'),
        (r'一晩', 'ひとばん'),
        (r'明日', 'あした'),
        (r'家中', 'いえじゅう'),
        (r'早よ', 'はよ'),
        (r'小っさい', 'ちっさい'),
        (r'迷た', 'まよた'),
        (r'迷て', 'まよて'),
        (r'思て', 'おもて'),
        (r'って言う', 'っていう'),
        (r'(?<=[なの])臭い|(?<=いい)臭い|(?<=すごい)臭い|臭い(?=[がをの])', 'におい'),
        (r'陽(?=[がはをもの])', 'ひ'),
        (r'お義兄さん|お兄さん', 'おにいさん'),
        (r'お義姉さん|お姉さん', 'おねえさん'),
        (r'言うて|ゆうて', 'ゆて'),
        (r'言うた|ゆうた', 'ゆた'),
        (r'仲良う|仲よー', 'なかよ'),
        (r'10年|１０年', 'じゅうねん'),
        (r'50年|５０年', 'ごじゅうねん'),
        (r'200円|２００円', 'にひゃくえん'),
        (r'8畳|８畳', 'はちじょう'),
        (r'4部屋|４部屋', 'よんへや'),
        (r'TV|テレビ', 'てれび'),
        (r'HP|ホームページ', 'ほーむぺーじ'),
        (r'FBI|ＦＢＩ', 'えふびーあい'),
        (r'大怪我|大ケガ', 'おおけが'),
        (r'開鎖|閉鎖', 'へいさ'),
        (r'オッホン|オルホン|オルルボン', 'おっほん'),
        (r'うわあ|わぁーーっ|わぁ|わあ', 'わあ'),
        (r'ありがとォ|ありがとう', 'ありがとう'),
        (r'ふぅー|フーッ|フ〜', 'ふー'),
        (r'ホー|ホゥ|ほう', 'ほう'),
        (r'どーした|どうした', 'どうした'),
        (r'オメー|おめえ', 'おめえ'),
        (r'じゃねー|じゃねえ', 'じゃねえ'),
        (r'できねぇ|できない|できねえ', 'できない'),
        (r'思えねぇ|思えねえ', 'おもえねえ'),
        (r'越されねえ|越されない', 'こされねえ'),
        (r'仲間じゃねぇ|仲間じゃねえ', 'なかまじゃねえ'),
        (r'でけぇ|でけえ', 'でけえ'),
        (r'みてぇ|みてえ', 'みてえ'),
        (r'ご飯|ごはん', 'ごはん'),
        (r'本当に|ホントに', 'ほんとに'),
        (r'伝えた後|伝えたあと', 'つたえたあと'),
        (r'遠の昔|とうの昔', 'とうのむかし'),
    ]
    special_map = {}
    for pat, reading in special_patterns:
        for m in re.finditer(pat, text):
            for p in range(m.start(), m.end()):
                if p not in special_map:
                    special_map[p] = (m.start(), m.end(), reading)

    norm_chars = []
    char_map = []
    pos = 0
    n = len(text)
    while pos < n:
        if pos in special_map:
            s_start, s_end, hira = special_map[pos]
            if pos == s_start:
                seg_len = s_end - s_start
                h_len = len(hira)
                for i, ch in enumerate(hira):
                    c_start = s_start + int(i * seg_len / h_len)
                    c_end = s_start + max(int((i + 1) * seg_len / h_len), 1)
                    norm_chars.append(ch)
                    char_map.append((c_start, s_end if i == h_len - 1 else min(s_end, max(c_start + 1, c_end))))
            pos = s_end
            continue

        nxt_spec = pos
        while nxt_spec < n and nxt_spec not in special_map:
            nxt_spec += 1
        chunk = text[pos:nxt_spec]
        sudachi_tok, sudachi_mode = _get_sudachi_tokenizer()
        if sudachi_tok is not None and sudachi_mode is not None:
            try:
                compact_c = []
                idx_m = []
                fw_ascii_digit = str.maketrans('０１２３４５６７８９', '0123456789')
                for ic, ch_c in enumerate(chunk):
                    if (
                        ch_c.isspace()
                        and 0 < ic < len(chunk) - 1
                        and _JP_CHAR_NO_SPACE_RE.match(chunk[ic - 1])
                        and _JP_CHAR_NO_SPACE_RE.match(chunk[ic + 1])
                        and ('\u3040' <= chunk[ic - 1] <= '\u309f' or '\u3040' <= chunk[ic + 1] <= '\u309f')
                    ):
                        continue
                    out_ch = ch_c
                    if '0' <= ch_c <= '9' or '０' <= ch_c <= '９':
                        prev_is_d = ic > 0 and ('0' <= chunk[ic - 1] <= '9' or '０' <= chunk[ic - 1] <= '９')
                        next_is_d = ic + 1 < len(chunk) and ('0' <= chunk[ic + 1] <= '9' or '０' <= chunk[ic + 1] <= '９')
                        if not prev_is_d and not next_is_d:
                            out_ch = ch_c.translate(fw_ascii_digit).translate(_JP_DIGIT_TO_KANJI)
                    compact_c.append(out_ch)
                    idx_m.append(ic)
                c_pos = 0
                for m in sudachi_tok.tokenize(''.join(compact_c), sudachi_mode):
                    surf = m.surface()
                    if not surf:
                        continue
                    cs, ce = c_pos, c_pos + len(surf)
                    c_pos = ce
                    if ce > len(idx_m):
                        break
                    os_i = pos + idx_m[cs]
                    oe_i = pos + idx_m[ce - 1] + 1
                    orig = text[os_i:oe_i]
                    for sub_m in re.finditer(r'[♡♥♪♬★☆]+|[\u4e00-\u9fff\u3005\u3006\u30f6\u3040-\u309f\u30a1-\u30fa\u30fc-\u30ffa-zA-Zａ-ｚＡ-Ｚ0-9０-９]+', orig):
                        sub_orig = sub_m.group(0)
                        sub_start = os_i + sub_m.start()
                        sub_end = os_i + sub_m.end()
                        if re.match(r'^[♡♥♪♬★☆]+$', sub_orig):
                            hira = sub_orig
                        elif len(sub_orig) == 1 and (sub_orig in _SINGLE_KANJI_DIGIT_READ or '0' <= sub_orig <= '9' or '０' <= sub_orig <= '９'):
                            k_d = sub_orig if sub_orig in _SINGLE_KANJI_DIGIT_READ else sub_orig.translate(fw_ascii_digit).translate(_JP_DIGIT_TO_KANJI)
                            hira = _SINGLE_KANJI_DIGIT_READ[k_d]
                        else:
                            if _KANJI_CHAR_RE.search(sub_orig):
                                sub_norm_k = sub_orig.translate(fw_ascii_digit)
                                if not m.is_oov() and (sub_orig == surf or re.sub(r'[\s\u3000]+', '', orig) == surf):
                                    raw_h = _kata_to_hira_safe(m.reading_form() or sub_orig)
                                    if surf == '私' and m.part_of_speech() and m.part_of_speech()[0] == '代名詞' and raw_h == 'わたくし':
                                        raw_h = 'わたし'
                                elif sub_norm_k in _SINGLE_KANJI_DIGIT_READ:
                                    raw_h = _SINGLE_KANJI_DIGIT_READ[sub_norm_k]
                                else:
                                    raw_h = to_hiragana(sub_orig)
                            else:
                                raw_h = _kata_to_hira_safe(sub_orig)
                            hira = jaconv.z2h(raw_h, kana=False, digit=True, ascii=True).lower()
                            hira = hira.translate(SMALL_TO_BIG)
                            hira = re.sub(r'[ー―—〜～~っッ]', '', hira)
                        if not hira:
                            continue
                        seg_len = sub_end - sub_start
                        h_len = len(hira)
                        for i, ch in enumerate(hira):
                            c_start = sub_start + int(i * seg_len / h_len)
                            c_end = sub_start + max(int((i + 1) * seg_len / h_len), 1)
                            norm_chars.append(ch)
                            char_map.append((c_start, sub_end if i == h_len - 1 else min(sub_end, max(c_start + 1, c_end))))
                pos = nxt_spec
                continue
            except Exception:
                pass
        cur = pos
        for item in _KKS.convert(chunk):
            orig = item['orig']
            o_len = len(orig)
            s_start, s_end = cur, cur + o_len
            cur = s_end
            for sub_m in re.finditer(r'[♡♥♪♬★☆]+|[\u4e00-\u9fff\u3005\u3006\u30f6\u3040-\u309f\u30a1-\u30fa\u30fc-\u30ffa-zA-Zａ-ｚＡ-Ｚ0-9０-９]+', orig):
                sub_orig = sub_m.group(0)
                sub_start = s_start + sub_m.start()
                sub_end = s_start + sub_m.end()
                if re.match(r'^[♡♥♪♬★☆]+$', sub_orig):
                    hira = sub_orig
                else:
                    raw_h = item['hira'] if sub_orig == orig else ''.join(x['hira'] for x in _KKS.convert(sub_orig))
                    hira = jaconv.z2h(raw_h, kana=False, digit=True, ascii=True).lower()
                    hira = hira.translate(SMALL_TO_BIG)
                    hira = re.sub(r'[ー―—〜～~っッ]', '', hira)
                if not hira:
                    continue
                seg_len = sub_end - sub_start
                h_len = len(hira)
                for i, ch in enumerate(hira):
                    c_start = sub_start + int(i * seg_len / h_len)
                    c_end = sub_start + max(int((i + 1) * seg_len / h_len), 1)
                    norm_chars.append(ch)
                    char_map.append((c_start, sub_end if i == h_len - 1 else min(sub_end, max(c_start + 1, c_end))))
        pos = nxt_spec

    norm_chars, char_map = _collapse_jp_long_vowels_with_map(norm_chars, char_map)
    return ''.join(norm_chars), char_map


def get_diff_masks(manga_jp, anime_jp):
    """إرجاع أقنعة ثلاثية الحالات (0=متطابق، 1=فارق حقيقي أحمر، 2=مرادف أو حشو أخضر)."""
    if not anime_jp or anime_jp == '—':
        return [1] * len(manga_jp or ''), []
    m_norm, m_map = build_phonetic_map(manga_jp)
    a_norm, a_map = build_phonetic_map(anime_jp)
    m_diff = [0] * len(manga_jp)
    a_diff = [0] * len(anime_jp)
    sm = SequenceMatcher(None, m_norm, a_norm, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ('replace', 'delete'):
            for idx in range(i1, i2):
                for p in range(m_map[idx][0], m_map[idx][1]):
                    m_diff[p] = 1
        if tag in ('replace', 'insert'):
            for idx in range(j1, j2):
                for p in range(a_map[idx][0], a_map[idx][1]):
                    a_diff[p] = 1
    _downgrade_soft_diffs(manga_jp, anime_jp, m_diff, a_diff)
    return m_diff, a_diff


_STANDALONE_KANJI_KUNYOMI = {
    '人': 'ひと',
    '金': 'かね',
    '日': 'ひ',
    '後': 'あと',
    '名': 'な',
    '陽': 'ひ',
    '館': 'やかた',
}
_KANJI_CHAR_RE = re.compile(r'[\u4e00-\u9fff々〆ヶ]')
_PURE_HIRA_RE = re.compile(r'^[\u3040-\u309fー]+$')
_EP_FURIGANA_PAIR_RE = re.compile(
    r'([\u4e00-\u9fff々〆ヶ]+)\s*[（\(]\s*([\u3040-\u309f\u30a1-\u30fc\s　ー]+?)\s*[）\)]([\u3040-\u309f]{1,3})?'
)
_COMMON_PARTICLES = {'が', 'を', 'に', 'は', 'の', 'で', 'も', 'と', 'へ', 'や', 'か'}
_DIFF_SPAN_SPLIT_RE = re.compile(
    r'(<span[^>]*?(?:#ff5252|#81c784)[^>]*>.*?</span>)', re.IGNORECASE | re.DOTALL
)
_HTML_TAG_STRIP_RE = re.compile(r'<[^>]+>')

_SUDACHI_TOKENIZER = None
_SUDACHI_SPLIT_MODE = None
_SUDACHI_INIT_TRIED = False


def _get_sudachi_tokenizer():
    """تحميل محلّل SudachiPy السياقي مرةً واحدةً فقط دون إنترنت (يعيد (None, None) عند عدم توفره)."""
    global _SUDACHI_TOKENIZER, _SUDACHI_SPLIT_MODE, _SUDACHI_INIT_TRIED
    if _SUDACHI_INIT_TRIED:
        return _SUDACHI_TOKENIZER, _SUDACHI_SPLIT_MODE
    _SUDACHI_INIT_TRIED = True
    try:
        from sudachipy import Dictionary, SplitMode
        _SUDACHI_TOKENIZER = Dictionary(dict='core').create()
        _SUDACHI_SPLIT_MODE = SplitMode.C
    except Exception:
        _SUDACHI_TOKENIZER = None
        _SUDACHI_SPLIT_MODE = None
    return _SUDACHI_TOKENIZER, _SUDACHI_SPLIT_MODE


def _kata_to_hira_safe(text):
    if not text:
        return ''
    if jaconv is not None:
        return jaconv.kata2hira(text)
    return text


def _split_kanji_ruby_segments(orig, reading, base_start, dmask):
    """
    تجريد الأوكوريغانا (الهيراغانا المشتركة في البداية والنهاية أو داخل الكلمة إن كانت واضحةً)
    كي تظهر الفوريغانا فوق حروف الكانجي فقط دون أن تشمل لواحق الهيراغانا.
    """
    if not orig:
        return []
    r = str(reading or '')
    if not r or _KANJI_CHAR_RE.search(r) or not _PURE_HIRA_RE.match(r) or r == orig:
        return [(orig, '', dmask[base_start:base_start + len(orig)])]

    ls = 0
    while ls < len(orig) and ls < len(r) and orig[ls] == r[ls] and not _KANJI_CHAR_RE.match(orig[ls]):
        ls += 1
    rs = 0
    while (
        rs < (len(orig) - ls)
        and rs < (len(r) - ls)
        and orig[-1 - rs] == r[-1 - rs]
        and not _KANJI_CHAR_RE.match(orig[-1 - rs])
    ):
        rs += 1

    out = []
    if ls > 0:
        out.append((orig[:ls], '', dmask[base_start:base_start + ls]))

    core_s = base_start + ls
    core_e = base_start + len(orig) - rs
    core_orig = orig[ls:len(orig) - rs if rs > 0 else len(orig)]
    core_r = r[ls:len(r) - rs if rs > 0 else len(r)]

    if core_orig:
        # إذا احتوى القلب على مقطع هيراغانا داخلي وحيد (مثل 取り戻/とりもど) نفصله بدقّة
        m_mid = re.match(r'^([\u4e00-\u9fff々〆ヶ]+)([\u3040-\u309f]+)([\u4e00-\u9fff々〆ヶ]+)$', core_orig)
        if m_mid:
            k1, mid_h, k2 = m_mid.group(1), m_mid.group(2), m_mid.group(3)
            first_hit = core_r.find(mid_h)
            if first_hit > 0 and core_r.find(mid_h, first_hit + 1) == -1 and first_hit + len(mid_h) < len(core_r):
                r1 = core_r[:first_hit]
                r2 = core_r[first_hit + len(mid_h):]
                k1_e = core_s + len(k1)
                mid_e = k1_e + len(mid_h)
                out.append((k1, r1, dmask[core_s:k1_e]))
                out.append((mid_h, '', dmask[k1_e:mid_e]))
                out.append((k2, r2, dmask[mid_e:core_e]))
            else:
                out.append((core_orig, core_r if (core_r and core_r != core_orig) else '', dmask[core_s:core_e]))
        else:
            out.append((core_orig, core_r if (core_r and core_r != core_orig) else '', dmask[core_s:core_e]))

    if rs > 0:
        out.append((orig[len(orig) - rs:], '', dmask[core_e:base_start + len(orig)]))
    return out


_JP_COMMON_OVERRIDES = {
    '通ら': 'とおら',
    '通る': 'とおる',
    '通って': 'とおって',
    '通り': 'とおり',
    '通れ': 'とおれ',
    '通ろ': 'とおろ',
    '迷た': 'まよた',
    '迷て': 'まよて',
    '思て': 'おもて',
    '小っさい': 'ちっさい',
    '早よ': 'はよ',
}
_JP_CHAR_NO_SPACE_RE = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff々〆ヶー]')


def extract_episode_furigana_map(jp_source):
    """
    استخراج خريطة الفوريغانا الصريحة من ملف ترجمة الحلقة الياباني (مثل 絡繰峠(からくりとうげ)).
    يدعم تمرير قائمة سطور jp_subs أو مسار الملف مباشرةً، ويحمي الأفعال من تعميم قراءة اللهجة.
    """
    raw_texts = []
    if isinstance(jp_source, str):
        valid_paths = [p for p in split_subtitle_paths(jp_source) if os.path.exists(p)]
        if valid_paths:
            try:
                parsed = parse_subtitle_file(valid_paths, lang='jp')
                raw_texts = [s.get('text', '') for s in parsed if s.get('text')]
            except Exception:
                raw_texts = []
    elif isinstance(jp_source, (list, tuple)) and jp_source and all(isinstance(x, str) for x in jp_source):
        valid_paths = [p for p in split_subtitle_paths(jp_source) if os.path.exists(p)]
        if valid_paths:
            try:
                parsed = parse_subtitle_file(valid_paths, lang='jp')
                raw_texts = [s.get('text', '') for s in parsed if s.get('text')]
            except Exception:
                raw_texts = []
        else:
            raw_texts = [str(s) for s in jp_source]
    elif jp_source:
        raw_texts = [s.get('text', '') if isinstance(s, dict) else str(s) for s in jp_source]

    furi_map = {}
    for txt in raw_texts:
        for m in _EP_FURIGANA_PAIR_RE.finditer(txt):
            kanji = m.group(1).strip()
            raw_r = m.group(2).strip()
            okuri = (m.group(3) or '').strip()
            if not kanji or not raw_r:
                continue
            r_parts = [re.sub(r'[\s　]+', '', _kata_to_hira_safe(p)) for p in re.split(r'[\s　]+', raw_r) if p.strip()]
            r_parts = [p for p in r_parts if p and _PURE_HIRA_RE.match(p)]
            if not r_parts:
                continue
            full_r = ''.join(r_parts)

            if len(r_parts) == 2:
                # مثال: 服部平次(はっとり へいじ) أو 遠山和葉(とおやま かずは)
                furi_map.setdefault(kanji, full_r)
                if len(kanji) == 4:
                    furi_map.setdefault(kanji[:2], r_parts[0])
                    furi_map.setdefault(kanji[2:], r_parts[1])
                continue

            # حماية أفعال اللهجات مثل 買(こ)うて / 使(つこ)うて من تعميمها على 買って / 使って
            if len(kanji) == 1 and okuri and okuri[0] not in _COMMON_PARTICLES:
                furi_map.setdefault(kanji + okuri, full_r + okuri)
                continue

            # قراءة بلا مسافات: الحذر من الفوريغانا الجزئية للأسماء مثل 毛利蘭(らん) أو 武田信一(のぶかず)
            if len(kanji) >= 3:
                if len(kanji) == 3 and len(full_r) <= 2:
                    furi_map.setdefault(kanji[-1], full_r)
                    continue
                if len(kanji) >= 4 and len(full_r) <= 4:
                    prefix_k = kanji[:2]
                    prefix_h = to_hiragana(prefix_k) if _KKS is not None else ''
                    if not (prefix_h and full_r.startswith(prefix_h[:2])):
                        furi_map.setdefault(kanji[2:], full_r)
                        continue
                if len(full_r) < len(kanji):
                    continue

            furi_map.setdefault(kanji, full_r)
    return furi_map


def parse_diff_html_to_text_and_mask(html_str, fallback_text=''):
    """استعادة النص الصافي وقناع الفوارق ثلاثي الحالات (0=عادي، 1=أحمر، 2=أخضر)."""
    if not html_str:
        t = str(fallback_text or '')
        return t, [0] * len(t)
    parts = _DIFF_SPAN_SPLIT_RE.split(str(html_str))
    plain_chunks = []
    mask = []
    for part in parts:
        if not part:
            continue
        if _DIFF_SPAN_SPLIT_RE.fullmatch(part):
            low = part.lower()
            code = 1 if '#ff5252' in low else (2 if '#81c784' in low else 0)
        else:
            code = 0
        seg_txt = html.unescape(_HTML_TAG_STRIP_RE.sub('', part))
        if not seg_txt:
            continue
        plain_chunks.append(seg_txt)
        mask.extend([code] * len(seg_txt))
    plain = ''.join(plain_chunks)
    if not plain and fallback_text:
        t = str(fallback_text)
        return t, [0] * len(t)
    return plain, mask


def build_furigana_runs(text, diff_mask=None, custom_map=None, pair_text=None):
    """
    بناء مقاطع (النص_الأساسي، الفوريغانا، قناع_الفوارق) مع تصفية التخمين للكلمات غير المعروفة.
    الأولوية دائمًا لفوريغانا ملف الحلقة (custom_map) ثم المحلّل السياقي SudachiPy مع الاستفادة من pair_text عند الحاجة.
    """
    if not text:
        return []
    src = str(text)
    if diff_mask is not None and len(diff_mask) == len(src):
        dmask = [int(x) if (isinstance(x, int) and not isinstance(x, bool)) else (1 if x else 0) for x in diff_mask]
    else:
        dmask = [0] * len(src)

    if not _KANJI_CHAR_RE.search(src):
        return [(src, '', dmask)]

    cmap = dict(_JP_COMMON_OVERRIDES)
    if custom_map:
        cmap.update(custom_map)
    c_keys = sorted([k for k in cmap.keys() if k and cmap.get(k) and k in src], key=len, reverse=True)

    # تقسيم أولي وفق تطابقات custom_map مع الاحتفاظ بالمؤشرات الدقيقة داخل dmask
    chunks = [(0, len(src), None)]
    for ck in c_keys:
        ck_len = len(ck)
        ck_r = str(cmap[ck]).strip()
        if not ck_r:
            continue
        new_chunks = []
        for s_idx, e_idx, forced in chunks:
            if forced is not None:
                new_chunks.append((s_idx, e_idx, forced))
                continue
            seg = src[s_idx:e_idx]
            pos = 0
            while True:
                hit = seg.find(ck, pos)
                if hit == -1:
                    if pos < len(seg):
                        new_chunks.append((s_idx + pos, e_idx, None))
                    break
                if hit > pos:
                    new_chunks.append((s_idx + pos, s_idx + hit, None))
                new_chunks.append((s_idx + hit, s_idx + hit + ck_len, ck_r))
                pos = hit + ck_len
        chunks = new_chunks

    runs = []
    sudachi_tok, sudachi_mode = _get_sudachi_tokenizer()

    for s_idx, e_idx, forced in chunks:
        if s_idx >= e_idx:
            continue
        seg = src[s_idx:e_idx]
        if forced is not None:
            runs.extend(_split_kanji_ruby_segments(seg, forced, s_idx, dmask))
            continue
        if not _KANJI_CHAR_RE.search(seg):
            runs.append((seg, '', dmask[s_idx:e_idx]))
            continue

        # الأولوية الثانية: محلّل SudachiPy السياقي مع تجاهل مسافات ملفات CC بين الأحرف اليابانية فقط
        if sudachi_tok is not None and sudachi_mode is not None:
            try:
                pair_kanji_hints = {}
                if pair_text and _KANJI_CHAR_RE.search(str(pair_text)):
                    for pb, pr, _ in build_furigana_runs(str(pair_text), None, custom_map, pair_text=None):
                        if pb and pr and len(pb) == 1 and _KANJI_CHAR_RE.match(pb):
                            pair_kanji_hints.setdefault(pb, pr)

                compact_chars = []
                idx_map = []
                seg_len = len(seg)
                for i_ch, ch in enumerate(seg):
                    if ch.isspace() and 0 < i_ch < seg_len - 1:
                        prev_c = seg[i_ch - 1]
                        next_c = seg[i_ch + 1]
                        if _JP_CHAR_NO_SPACE_RE.match(prev_c) and _JP_CHAR_NO_SPACE_RE.match(next_c) and ('\u3040' <= prev_c <= '\u309f' or '\u3040' <= next_c <= '\u309f'):
                            continue
                    compact_chars.append(ch)
                    idx_map.append(i_ch)
                compact_seg = ''.join(compact_chars)

                morphemes = list(sudachi_tok.tokenize(compact_seg, sudachi_mode))
                c_cursor = 0
                orig_emitted_end = 0
                for m_i, m in enumerate(morphemes):
                    surf = m.surface()
                    if not surf:
                        continue
                    c_start = c_cursor
                    c_end = c_cursor + len(surf)
                    c_cursor = c_end
                    if c_end > len(idx_map):
                        break
                    o_start = idx_map[c_start]
                    o_end = idx_map[c_end - 1] + 1
                    # بثّ أي مسافات متخطاة بين المقاطع للحفاظ التام على محاذاة النص وقناع الفوارق
                    if o_start > orig_emitted_end:
                        runs.append((seg[orig_emitted_end:o_start], '', dmask[s_idx + orig_emitted_end:s_idx + o_start]))
                    t_start = s_idx + o_start
                    t_end = s_idx + o_end
                    orig_emitted_end = o_end
                    actual_surf = seg[o_start:o_end]

                    pos0 = m.part_of_speech()[0] if m.part_of_speech() else ''
                    if not _KANJI_CHAR_RE.search(actual_surf) or m.is_oov():
                        runs.append((actual_surf, '', dmask[t_start:t_end]))
                        continue
                    hira_r = _kata_to_hira_safe(m.reading_form() or '')
                    if actual_surf == '私' and pos0 == '代名詞' and hira_r == 'わたくし':
                        hira_r = 'わたし'
                    if len(actual_surf) == 1 and _KANJI_CHAR_RE.match(actual_surf):
                        if pos0 == '動詞' and m_i + 1 < len(morphemes):
                            next_surf = morphemes[m_i + 1].surface() or ''
                            if next_surf and len(hira_r) >= 2 and hira_r.endswith(next_surf[0]) and '\u3040' <= next_surf[0] <= '\u309f':
                                hira_r = hira_r[:-1]
                        elif pos0 == '名詞' and actual_surf in pair_kanji_hints and pair_kanji_hints[actual_surf] != hira_r:
                            hira_r = pair_kanji_hints[actual_surf]
                    if not hira_r or _KANJI_CHAR_RE.search(hira_r) or not _PURE_HIRA_RE.match(hira_r) or hira_r == actual_surf:
                        runs.append((actual_surf, '', dmask[t_start:t_end]))
                        continue
                    runs.extend(_split_kanji_ruby_segments(actual_surf, hira_r, t_start, dmask))
                if orig_emitted_end < seg_len:
                    runs.append((seg[orig_emitted_end:], '', dmask[s_idx + orig_emitted_end:e_idx]))
                continue
            except Exception:
                pass

        # بديل احتياطي: pykakasi عند عدم توفر SudachiPy
        if _KKS is None:
            runs.append((seg, '', dmask[s_idx:e_idx]))
            continue

        toks = []  # (s, e, text, ruby, is_kanji, has_okuri)
        cursor = s_idx
        for item in _KKS.convert(seg):
            orig = item.get('orig', '')
            if not orig:
                continue
            o_len = len(orig)
            t_start = cursor
            t_end = cursor + o_len
            cursor = t_end

            if not _KANJI_CHAR_RE.search(orig):
                toks.append((t_start, t_end, orig, '', False, False))
                continue

            hira = _kata_to_hira_safe(item.get('hira', ''))
            if not hira or _KANJI_CHAR_RE.search(hira):
                toks.append((t_start, t_end, orig, '', True, False))
                continue

            # تجريد الأوكوريغانا (الهيراغانا المشتركة في البداية والنهاية) كي تظهر الفوريغانا فوق الكانجي فقط
            ls = 0
            while ls < len(orig) and ls < len(hira) and orig[ls] == hira[ls] and not _KANJI_CHAR_RE.match(orig[ls]):
                ls += 1
            rs = 0
            while (
                rs < (len(orig) - ls)
                and rs < (len(hira) - ls)
                and orig[-1 - rs] == hira[-1 - rs]
                and not _KANJI_CHAR_RE.match(orig[-1 - rs])
            ):
                rs += 1

            has_okuri = (ls > 0 or rs > 0)
            if ls > 0:
                toks.append((t_start, t_start + ls, orig[:ls], '', False, False))
            core_s = t_start + ls
            core_e = t_end - rs
            core_orig = orig[ls:len(orig) - rs if rs > 0 else len(orig)]
            core_hira = hira[ls:len(hira) - rs if rs > 0 else len(hira)]
            if core_orig:
                valid_ruby = core_hira if (core_hira and _PURE_HIRA_RE.match(core_hira) and core_hira != core_orig) else ''
                toks.append((core_s, core_e, core_orig, valid_ruby, True, has_okuri))
            if rs > 0:
                toks.append((t_end - rs, t_end, orig[len(orig) - rs:], '', False, False))

        # مرشّح منع التخمين: إذا تكوّن تسلسل من كانجيَين فأكثر كلها مفردة، فالكلمة غير موجودة في القاموس
        i = 0
        n_t = len(toks)
        while i < n_t:
            if toks[i][4]:
                j = i
                while j < n_t and toks[j][4]:
                    j += 1
                run = toks[i:j]
                if len(run) >= 2 and all(len(t[2]) == 1 for t in run):
                    for t_s, t_e, t_txt, _, _, _ in run:
                        runs.append((t_txt, '', dmask[t_s:t_e]))
                else:
                    for t_s, t_e, t_txt, t_ruby, _, t_okuri in run:
                        if len(run) == 1 and not t_okuri and len(t_txt) == 1 and t_txt in _STANDALONE_KANJI_KUNYOMI:
                            prev_ch = src[t_s - 1] if t_s > 0 else ''
                            next_ch = src[t_e] if t_e < len(src) else ''
                            is_adj_num = prev_ch.isdigit() or next_ch.isdigit()
                            is_adj_kanji = bool((prev_ch and _KANJI_CHAR_RE.match(prev_ch)) or (next_ch and _KANJI_CHAR_RE.match(next_ch)))
                            if not is_adj_num and not is_adj_kanji:
                                t_ruby = _STANDALONE_KANJI_KUNYOMI[t_txt]
                        runs.append((t_txt, t_ruby, dmask[t_s:t_e]))
                i = j
            else:
                t_s, t_e, t_txt, _, _, _ = toks[i]
                runs.append((t_txt, '', dmask[t_s:t_e]))
                i += 1
    return runs


def format_diff_rich_html(text, mask):
    """تنسيق النص بصيغة HTML لعرض الفوارق الحقيقية بالأحمر والمرادفات/الحشو بالأخضر."""
    if not text or text == '—':
        return '<span style="color:#78909c;">—</span>'
    if not mask:
        return html.escape(text)
    out = []
    i = 0
    n = len(text)
    while i < n:
        raw_v = mask[i]
        v = int(raw_v) if (isinstance(raw_v, int) and not isinstance(raw_v, bool)) else (1 if raw_v else 0)
        if v in (1, 2):
            j = i
            while j < n:
                rv_j = mask[j]
                vj = int(rv_j) if (isinstance(rv_j, int) and not isinstance(rv_j, bool)) else (1 if rv_j else 0)
                if vj != v:
                    break
                j += 1
            seg = html.escape(text[i:j])
            if v == 1:
                out.append(f'<span style="color:#ff5252; font-weight:bold; background-color:rgba(255,82,82,0.16);">{seg}</span>')
            else:
                out.append(f'<span style="color:#81c784; font-weight:bold; background-color:rgba(102,187,106,0.18);">{seg}</span>')
            i = j
        else:
            out.append(html.escape(text[i]))
            i += 1
    return ''.join(out)


_EN_GLUE_WORDS = frozenset({
    "the", "to", "of", "in", "on", "at", "a", "i", "is", "it", "an", "or", "as", "by",
    "we", "he", "me", "my", "no", "so", "up", "do", "be", "you", "are", "not", "and",
    "for", "that", "this", "with", "have", "from", "they", "your", "what", "will",
    "can", "but", "all", "one", "out", "get", "got", "say", "take", "should", "could",
    "would", "now", "even", "him", "her", "his", "she", "our", "was", "were", "has",
    "had", "did", "does",
})

_EN_VOCATIVE_SKIP = frozenset({
    "too", "though", "right", "please", "man", "sir", "kid", "boy", "girl", "bro",
    "dude", "pal", "buddy", "boss", "captain", "doctor", "master", "sensei", "hey",
    "huh", "eh", "no", "yes", "yeah", "ok", "okay", "wait", "well", "now", "then",
    "here", "there", "indeed", "either", "anyway", "really", "seriously", "honestly",
    "thanks",
})

_EN_CONTRACTION_MAP = (
    (r"\bIMA\b", "I'm a"),
    (r"\bIM\b", "I'm"),
    (r"\bIVE\b", "I've"),
    (r"\bWEVE\b", "we've"),
    (r"\bYOURE\b", "you're"),
    (r"\bYOUD\b", "you'd"),
    (r"\bTHEYRE\b", "they're"),
    (r"\bTHEYVE\b", "they've"),
    (r"\bCANT\b", "can't"),
    (r"\bDONT\b", "don't"),
    (r"\bWONT\b", "won't"),
    (r"\bDIDNT\b", "didn't"),
    (r"\bDOESNT\b", "doesn't"),
    (r"\bISNT\b", "isn't"),
    (r"\bARENT\b", "aren't"),
    (r"\bWASNT\b", "wasn't"),
    (r"\bWERENT\b", "weren't"),
    (r"\bHAVENT\b", "haven't"),
    (r"\bHASNT\b", "hasn't"),
    (r"\bWOULDNT\b", "wouldn't"),
    (r"\bCOULDNT\b", "couldn't"),
    (r"\bSHOULDNT\b", "shouldn't"),
    (r"\bSHOULDVE\b", "should've"),
    (r"\bCOULDVE\b", "could've"),
    (r"\bWOULDVE\b", "would've"),
)

_EN_JP_REAL_CHAR_RE = re.compile(r'[\u3041-\u3096\u30a1-\u30fa\u4e00-\u9fff]')

_WORDNINJA_MOD = None
_WORDNINJA_DICT = None
_WORDNINJA_INIT = False


def _get_wordninja():
    global _WORDNINJA_MOD, _WORDNINJA_DICT, _WORDNINJA_INIT
    if _WORDNINJA_INIT:
        return _WORDNINJA_MOD, _WORDNINJA_DICT
    _WORDNINJA_INIT = True
    try:
        import wordninja as _wn
        _WORDNINJA_MOD = _wn
        _WORDNINJA_DICT = frozenset(_wn.DEFAULT_LANGUAGE_MODEL._wordcost.keys())
    except Exception:
        _WORDNINJA_MOD = None
        _WORDNINJA_DICT = None
    return _WORDNINJA_MOD, _WORDNINJA_DICT


def _split_glued_en_token(tok: str) -> str:
    wn, wn_dict = _get_wordninja()
    if wn is None or not wn_dict:
        return tok
    low = tok.lower()
    if len(low) < 3 or low in wn_dict:
        return tok
    parts = wn.split(low)
    if len(parts) < 2:
        return tok
    if not all(p in wn_dict for p in parts):
        return tok
    if any(len(p) == 1 and p not in ("a", "i") for p in parts):
        return tok
    if not any(p in _EN_GLUE_WORDS for p in parts):
        return tok
    return " ".join(parts)


def clean_and_normalize_english_ocr(text: str, from_vlm: bool = False) -> str:
    """تنظيف نصوص OCR الإنجليزية: فك الشرطة السطرية، ضبط المسافات والاختصارات، وتحويل ALL CAPS إلى حالة جملة طبيعية."""
    if not text:
        return ""
    s = str(text).strip()
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    # 0. إصلاح أخطاء التمييز الشائعة بين الأرقام والحروف داخل الكلمات الإنجليزية
    s = re.sub(r'(?<=[A-Za-z])0(?=[A-Za-z])', 'O', s)
    s = re.sub(r'(?<=[A-Za-z])1(?=[A-Za-z])', 'I', s)
    s = re.sub(r"\bYol're\b", "You're", s, flags=re.I)
    s = re.sub(
        r"\b1\s+(?=(?:got|am|was|will|can|can't|don't|didn't|won't|have|had|need|want|know|think|should|could|would|feel|see|hear|just|still|really|never|always)\b)",
        "I ",
        s,
        flags=re.I,
    )
    # 1. فك الشرطة بين جزأي كلمة مقسومة على سطرين (PRES- SURE? -> PRESSURE?)
    s = re.sub(r'([A-Za-z]{2,})-\s+([A-Za-z]{2,})', r'\1\2', s)
    # 2. إزالة المسافات الزائدة قبل علامات الترقيم وحول الفاصلة العليا
    s = re.sub(r'\s+([!?.,;:])', r'\1', s)
    s = re.sub(r"([A-Za-z])\s*'\s*([A-Za-z])", r"\1'\2", s)
    # 3. إضافة مسافة بعد الفاصلة/النقطة/علامة الاستفهام/التعجب عند التصاقها بحرف
    s = re.sub(r'([,;:])([A-Za-z])', r'\1 \2', s)
    s = re.sub(r'(\.{3}|[!?]+|\.)([A-Za-z])', r'\1 \2', s)
    # 4. فصل لاحقة الاختصار الملتصقة بالكلمة التالية (YOU'REA -> YOU'RE A, I'DSAY -> I'D SAY)
    s = re.sub(r"([A-Za-z]+'(?:re|ve|ll|d|m|s|t))([A-Za-z]+)", r"\1 \2", s, flags=re.I)
    # 5. تصحيح الاختصارات المفقودة الفاصلة العليا
    for pat, repl in _EN_CONTRACTION_MAP:
        s = re.sub(pat, repl, s, flags=re.I)
    # 6. فك الكلمات الملتصقة بأمان باستخدام wordninja (يتجاوزها لمخرجات VLM لأن مسافاتها دقيقة أصلًا)
    if not from_vlm:
        def _fix_word_or_contraction(m):
            prefix = m.group(1)
            suffix = m.group(2) or ""
            return _split_glued_en_token(prefix) + suffix
        s = re.sub(r"\b([A-Za-z]+)('(?:re|ve|ll|d|m|s|t))?\b", _fix_word_or_contraction, s)
    if from_vlm:
        s = re.sub(r'!{4,}', '!!!', s)
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'\s+([!?.,;:])', r'\1', s)

    # 7. تحويل ALL CAPS إلى حالة جملة طبيعية (حساب النسبة قبل فك الكلمات لأن wordninja يُرجع أحرفًا صغيرة)
    raw_alpha = [ch for ch in text if ch.isascii() and ch.isalpha()]
    caps_thresh = 0.55 if from_vlm else 0.75
    is_all_caps = len(raw_alpha) >= 2 and (sum(1 for ch in raw_alpha if ch.isupper()) / len(raw_alpha)) >= caps_thresh
    if is_all_caps:
        s = s.lower()
        _, wn_dict = _get_wordninja()
        # تعظيم الحرف الأول في بداية الفقاعة وبعد علامات نهاية الجملة
        s = re.sub(r'^([^A-Za-z]*)([a-z])', lambda m: m.group(1) + m.group(2).upper(), s)
        s = re.sub(
            r'((?:\.{3}|[.!?]+)["\')\]\s]+)([a-z])',
            lambda m: m.group(1) + m.group(2).upper(),
            s,
        )
        # تعظيم الضمير I واختصاراته دائمًا
        s = re.sub(r"\bi(?='(?:m|d|ve|ll)\b|\b)", "I", s)
        # تعظيم أسماء العلم بعد الفاصلة قبل نهاية الجملة (مثل ", Vegapunk!!")
        def _cap_vocative(m):
            word, punct = m.group(1), m.group(2)
            if word.lower() in _EN_VOCATIVE_SKIP:
                return m.group(0)
            return f", {word[0].upper() + word[1:]}{punct}"
        s = re.sub(r',\s+([a-z][a-z\'-]{1,})([.!?]+(?:\s|$))', _cap_vocative, s)
        # تعظيم الكلمات غير الموجودة في القاموس الإنجليزي (مثل Kuma, Kizaru, Vegapunk, Labophase)
        if wn_dict:
            def _cap_proper(m):
                base, poss = m.group(1), m.group(2) or ""
                low = base.lower()
                if len(low) >= 3 and low not in wn_dict and base[0].islower():
                    return base[0].upper() + base[1:] + poss
                return m.group(0)
            s = re.sub(r"\b([A-Za-z]+)('s)?\b", _cap_proper, s)

    return s


def _resolve_en_rec_model_path() -> str:
    candidates = []
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, "ocr_assets", "en_PP-OCRv4_rec_infer.onnx"))
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(os.path.join(meipass, "ocr_assets", "en_PP-OCRv4_rec_infer.onnx"))
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(base_dir, "ocr_assets", "en_PP-OCRv4_rec_infer.onnx"))
    for p in candidates:
        if os.path.isfile(p) and os.path.getsize(p) > 100000:
            return p
    return ""


class LatinOCROnnx:
    """محرك قراءة النصوص الإنجليزية واللاتينية محليًّا (RapidOCR ONNX + en_PP-OCRv4) كمساند لمحرك Manga-OCR."""
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        self._ocr = None
        self._rec_only = None
        self._init_done = False
        self.available = False
        if ai_runtime is not None:
            ai_runtime.register_model_holder(self)

    def is_loaded(self) -> bool:
        return self._ocr is not None or self._rec_only is not None

    def release_model(self) -> bool:
        had = self.is_loaded()
        self._ocr = None
        self._rec_only = None
        self._init_done = False
        return had

    def detect_boxes_raw(self, img_bgr):
        """إرجاع صناديق النصوص اللاتينية بصيغة [(x0, y0, x1, y1, text, score), ...]."""
        self._ensure_loaded()
        if not self.available or self._ocr is None or img_bgr is None or img_bgr.size == 0:
            return []
        if ai_runtime is not None:
            ai_runtime.touch_model_holder(self)
        try:
            result, _ = self._ocr(img_bgr)
            out = []
            for entry in (result or []):
                if not entry or len(entry) < 3:
                    continue
                box, txt, sc = entry[0], str(entry[1] or "").strip(), float(entry[2] or 0.0)
                if not txt:
                    continue
                xs = [float(p[0]) for p in box]
                ys = [float(p[1]) for p in box]
                out.append((int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)), txt, sc))
            return out
        except Exception:
            return []

    def _ensure_loaded(self):
        if self._init_done:
            return
        self._init_done = True
        try:
            from rapidocr_onnxruntime import RapidOCR
            en_rec = _resolve_en_rec_model_path()
            kwargs = dict(
                use_cls=False,
                box_thresh=0.30,
                thresh=0.25,
                unclip_ratio=2.2,
                text_score=0.30,
            )
            if en_rec:
                kwargs["rec_model_path"] = en_rec
            self._ocr = RapidOCR(**kwargs)
            rec_kwargs = dict(use_det=False, use_cls=False)
            if en_rec:
                rec_kwargs["rec_model_path"] = en_rec
            try:
                self._rec_only = RapidOCR(**rec_kwargs)
            except Exception:
                self._rec_only = None
            self.available = True
        except Exception:
            self._ocr = None
            self._rec_only = None
            self.available = False

    def recognize(self, img_bgr_or_pil):
        self._ensure_loaded()
        if not self.available or self._ocr is None:
            return '', 0.0
        if ai_runtime is not None:
            ai_runtime.touch_model_holder(self)
        try:
            if isinstance(img_bgr_or_pil, np.ndarray):
                arr = img_bgr_or_pil
                if arr.ndim == 2:
                    img_bgr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
                elif arr.shape[2] == 4:
                    img_bgr = cv2.cvtColor(arr, cv2.COLOR_BGRA2BGR)
                else:
                    img_bgr = arr.copy()
            else:
                img_rgb = np.asarray(img_bgr_or_pil.convert('RGB'))
                img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)

            if img_bgr is None or img_bgr.size == 0:
                return '', 0.0

            h, w = img_bgr.shape[:2]
            scale = min(4.0, max(2.5, 360.0 / max(1, min(h, w))))
            up = cv2.resize(
                img_bgr,
                (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                interpolation=cv2.INTER_CUBIC,
            )
            blur = cv2.GaussianBlur(up, (0, 0), 1.2)
            up = cv2.addWeighted(up, 1.35, blur, -0.35, 0)
            img_bgr = cv2.copyMakeBorder(up, 32, 32, 32, 32, cv2.BORDER_CONSTANT, value=(255, 255, 255))

            result, _ = self._ocr(img_bgr)
            if not result:
                return '', 0.0

            items = []
            scores = []
            heights = []
            for entry in result:
                if not entry or len(entry) < 3:
                    continue
                box, txt, score = entry[0], str(entry[1] or '').strip(), float(entry[2] or 0.0)
                if not txt:
                    continue
                xs = [float(p[0]) for p in box]
                ys = [float(p[1]) for p in box]
                cx = sum(xs) / max(1, len(xs))
                cy = sum(ys) / max(1, len(ys))
                x0, x1 = min(xs), max(xs)
                y0, y1 = min(ys), max(ys)
                bw_box = max(1.0, x1 - x0)
                bh = max(1.0, y1 - y0)

                # تقسيم السطرين المتلاصقين رأسيًّا (مثل GUARD / POINT!!) عند انخفاض الحبر في المنتصف
                if self._rec_only is not None and bh > 0.48 * bw_box and bh >= 55.0 and score < 0.85:
                    ih_b, iw_b = img_bgr.shape[:2]
                    ix0, iy0 = max(0, int(x0)), max(0, int(y0))
                    ix1, iy1 = min(iw_b, int(x1)), min(ih_b, int(y1))
                    sub = img_bgr[iy0:iy1, ix0:ix1]
                    if sub.size > 0 and sub.shape[0] >= 40 and sub.shape[1] >= 40:
                        gray_s = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
                        row_ink = (gray_s < 140).sum(axis=1)
                        sh = sub.shape[0]
                        m0, m1 = int(sh * 0.30), int(sh * 0.70)
                        if m1 > m0 + 2:
                            split_y = m0 + int(np.argmin(row_ink[m0:m1]))
                            top_max = int(row_ink[:split_y].max()) if split_y > 0 else 0
                            bot_max = int(row_ink[split_y:].max()) if split_y < sh else 0
                            peak = max(top_max, bot_max)
                            if peak > 0 and row_ink[split_y] <= 0.45 * peak:
                                pad_t = cv2.copyMakeBorder(sub[:split_y, :], 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=(255, 255, 255))
                                pad_b = cv2.copyMakeBorder(sub[split_y:, :], 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=(255, 255, 255))
                                r_top, _ = self._rec_only(pad_t)
                                r_bot, _ = self._rec_only(pad_b)
                                if r_top and r_bot and r_top[0] and r_bot[0]:
                                    t_txt = str(r_top[0][0] or '').strip()
                                    t_sc = float(r_top[0][1] or 0.0)
                                    b_txt = str(r_bot[0][0] or '').strip()
                                    b_sc = float(r_bot[0][1] or 0.0)
                                    avg_split = 0.5 * (t_sc + b_sc)
                                    old_alpha = sum(1 for c in txt if c.isascii() and c.isalpha())
                                    new_alpha = sum(1 for c in (t_txt + b_txt) if c.isascii() and c.isalpha())
                                    if t_txt and b_txt and (avg_split >= score or (new_alpha > old_alpha and avg_split >= 0.55)):
                                        items.append((y0 + split_y * 0.5, x0, cx, max(1.0, float(split_y)), t_txt, t_sc))
                                        items.append((y0 + split_y + (sh - split_y) * 0.5, x0, cx, max(1.0, float(sh - split_y)), b_txt, b_sc))
                                        scores.extend([t_sc, b_sc])
                                        heights.extend([max(1.0, float(split_y)), max(1.0, float(sh - split_y))])
                                        continue

                items.append((cy, x0, cx, bh, txt, score))
                scores.append(score)
                heights.append(bh)

            if not items:
                return '', 0.0

            med_h = float(np.median(heights)) if heights else 20.0
            line_tol = max(8.0, 0.6 * med_h)

            items.sort(key=lambda it: (it[0], it[1]))
            lines = []
            for it in items:
                placed = False
                for line in lines:
                    line_cy = sum(x[0] for x in line) / len(line)
                    if abs(it[0] - line_cy) <= line_tol:
                        line.append(it)
                        placed = True
                        break
                if not placed:
                    lines.append([it])

            lines.sort(key=lambda ln: sum(x[0] for x in ln) / len(ln))
            out_parts = []
            for ln in lines:
                ln.sort(key=lambda x: x[1])
                out_parts.append(' '.join(x[4] for x in ln))
            joined = ' '.join(out_parts)
            joined = clean_and_normalize_english_ocr(joined)
            avg_score = sum(scores) / max(1, len(scores))
            return joined, avg_score
        except Exception:
            return '', 0.0


def _is_degenerate_jp_ocr(text: str) -> bool:
    """كشف هلوسة وتكرار نموذج اليابانية عند قراءة فقاعات إنجليزية أو مؤثرات."""
    if not text:
        return True
    cleaned = re.sub(r'[\s\u3000・….,。、!！?？ー─―]+', '', text)
    if not cleaned:
        return True
    if re.search(r'(.)\1{4,}', cleaned):
        return True
    if re.search(r'(.{2,4})\1{3,}', cleaned):
        return True
    if len(cleaned) >= 12 and (len(set(cleaned)) / len(cleaned)) < 0.25:
        return True
    return False


def _bytes_to_unicode():
    bs = (
        list(range(ord("!"), ord("~") + 1))
        + list(range(ord("¡"), ord("¬") + 1))
        + list(range(ord("®"), ord("ÿ") + 1))
    )
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return dict(zip(bs, [chr(c) for c in cs]))


def _is_non_english_noise(text: str) -> bool:
    """رفض مخرجات الضجيج مثل 7/7/1/1/1/1 أو 00.00.00 التي لا تمثل نصًّا إنجليزيًّا حقيقيًّا."""
    s = (text or "").strip()
    if not s:
        return True
    alpha = sum(1 for c in s if c.isascii() and c.isalpha())
    noise = sum(1 for c in s if c.isdigit() or c in "/\\|._-")
    if alpha == 0:
        return True
    if alpha < 2 and noise >= 3:
        return True
    if noise >= 4 and noise >= alpha * 1.2:
        return True
    return False


def _order_florence_regions_manga_rtl(regions):
    """ترتيب أجزاء نص Florence-2 بنهج المانغا: تجميع أسطر كل فص، ثم الفصوص من اليمين إلى اليسار ومن الأعلى إلى الأسفل."""
    if not regions:
        return ""
    if len(regions) == 1:
        return regions[0][0]

    heights = [max(4.0, r[4] - r[2]) for r in regions]
    med_h = float(np.median(heights)) if heights else 20.0
    n = len(regions)
    parent = list(range(n))

    def _find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def _union(i, j):
        ri, rj = _find(i), _find(j)
        if ri != rj:
            parent[rj] = ri

    for i in range(n):
        _, ax1, ay1, ax2, ay2 = regions[i]
        for j in range(i + 1, n):
            _, bx1, by1, bx2, by2 = regions[j]
            x_gap = max(0.0, max(ax1, bx1) - min(ax2, bx2))
            y_gap = max(0.0, max(ay1, by1) - min(ay2, by2))
            # السطران ينتميان لنفس الفقاعة إذا تداخلا أفقيًّا (أو تقاربا جدًّا) وكانت المسافة الرأسية طبيعية
            if x_gap <= med_h * 0.85 and y_gap <= med_h * 1.55:
                _union(i, j)

    clusters = {}
    for i, reg in enumerate(regions):
        clusters.setdefault(_find(i), []).append(reg)

    blocks = []
    for cl in clusters.values():
        # ترتيب الأسطر داخل الفص الواحد: من الأعلى إلى الأسفل ثم من اليسار إلى اليمين
        cl.sort(key=lambda r: ((r[2] + r[4]) * 0.5, r[1]))
        bx1 = min(r[1] for r in cl)
        by1 = min(r[2] for r in cl)
        bx2 = max(r[3] for r in cl)
        by2 = max(r[4] for r in cl)
        txt = " ".join(r[0] for r in cl if r[0]).strip()
        if txt:
            blocks.append((bx1, by1, bx2, by2, txt))

    if not blocks:
        return ""

    # تجميع الفصوص في صفوف أفقية: الصفوف من الأعلى إلى الأسفل، وداخل كل صف من اليمين إلى اليسار
    blocks.sort(key=lambda b: ((b[1] + b[3]) * 0.5, -((b[0] + b[2]) * 0.5)))
    rows = []
    for b in blocks:
        placed = False
        b_h = max(1.0, b[3] - b[1])
        for row in rows:
            ry1 = min(x[1] for x in row)
            ry2 = max(x[3] for x in row)
            r_h = max(1.0, ry2 - ry1)
            ov = max(0.0, min(b[3], ry2) - max(b[1], ry1))
            if ov >= 0.30 * min(b_h, r_h):
                row.append(b)
                placed = True
                break
        if not placed:
            rows.append([b])

    rows.sort(key=lambda row: min(x[1] for x in row))
    ordered_texts = []
    for row in rows:
        row.sort(key=lambda x: -((x[0] + x[2]) * 0.5))
        for b in row:
            ordered_texts.append(b[4])

    return " ".join(ordered_texts).strip()


class EnglishComicOCROnnx:
    """محرك قراءة الفقاعات الإنجليزية والكوميكس بدقة عالية محليًّا (Florence-2-base-ft INT8 ONNX) دون PyTorch."""
    _instance = None

    @classmethod
    def get_instance(cls, model_dir=None):
        if cls._instance is None:
            if model_dir is None:
                candidates = []
                if getattr(sys, "frozen", False):
                    exe_dir = os.path.dirname(sys.executable)
                    candidates.append(os.path.join(exe_dir, "models", "florence2_ocr"))
                    meipass = getattr(sys, "_MEIPASS", "")
                    if meipass:
                        candidates.append(os.path.join(meipass, "models", "florence2_ocr"))
                base_dir = os.path.dirname(os.path.abspath(__file__))
                candidates.append(os.path.join(base_dir, "models", "florence2_ocr"))
                candidates.append(os.path.expanduser("~/.cache/Mutarris/models/florence2_ocr"))
                model_dir = candidates[0]
                for cand in candidates:
                    if os.path.isdir(cand) and os.path.isfile(os.path.join(cand, "vision_encoder_int8.onnx")):
                        model_dir = cand
                        break
            cls._instance = cls(model_dir)
        return cls._instance

    def __init__(self, model_dir, img_size=384):
        self.model_dir = model_dir
        self.img_size = int(img_size)
        self.available = False
        self._vision = None
        self._embed = None
        self._encoder = None
        self._decoder = None
        self._id2tok = {}
        self._u2b = {}
        self._prompt_embeds = None
        self._use_cache_name = None
        self._req_files = (
            "vision_encoder_int8.onnx",
            "embed_tokens_int8.onnx",
            "encoder_model_int8.onnx",
            "decoder_model_merged_int8.onnx",
            "vocab.json",
        )
        if ort is None:
            return
        if not all(os.path.isfile(os.path.join(model_dir, fn)) for fn in self._req_files):
            return
        self.available = True
        if ai_runtime is not None:
            ai_runtime.register_model_holder(self)
        self._ensure_loaded()

    def is_loaded(self) -> bool:
        return self._vision is not None or self._decoder is not None

    def release_model(self) -> bool:
        had = self.is_loaded()
        self._vision = None
        self._embed = None
        self._encoder = None
        self._decoder = None
        self._prompt_embeds = None
        return had

    def _ensure_loaded(self) -> bool:
        if self._vision is not None and self._embed is not None and self._encoder is not None and self._decoder is not None:
            return True
        if ort is None or not all(os.path.isfile(os.path.join(self.model_dir, fn)) for fn in self._req_files):
            self.available = False
            return False
        try:
            threads = max(1, (os.cpu_count() or 4) - 1)
            if ai_runtime is not None:
                # Florence-2 INT8 stays on CPU for stable dynamic vision/KV shapes across OSes
                self._vision, _ = ai_runtime.create_onnx_session(os.path.join(self.model_dir, "vision_encoder_int8.onnx"), allow_gpu=False, threads=threads, tag="florence_vision")
                self._embed, _ = ai_runtime.create_onnx_session(os.path.join(self.model_dir, "embed_tokens_int8.onnx"), allow_gpu=False, threads=threads, tag="florence_embed")
                self._encoder, _ = ai_runtime.create_onnx_session(os.path.join(self.model_dir, "encoder_model_int8.onnx"), allow_gpu=False, threads=threads, tag="florence_encoder")
                self._decoder, _ = ai_runtime.create_onnx_session(os.path.join(self.model_dir, "decoder_model_merged_int8.onnx"), allow_gpu=False, threads=threads, tag="florence_decoder")
            else:
                sess_opts = ort.SessionOptions()
                sess_opts.intra_op_num_threads = threads
                self._vision = ort.InferenceSession(os.path.join(self.model_dir, "vision_encoder_int8.onnx"), sess_opts, providers=["CPUExecutionProvider"])
                self._embed = ort.InferenceSession(os.path.join(self.model_dir, "embed_tokens_int8.onnx"), sess_opts, providers=["CPUExecutionProvider"])
                self._encoder = ort.InferenceSession(os.path.join(self.model_dir, "encoder_model_int8.onnx"), sess_opts, providers=["CPUExecutionProvider"])
                self._decoder = ort.InferenceSession(os.path.join(self.model_dir, "decoder_model_merged_int8.onnx"), sess_opts, providers=["CPUExecutionProvider"])

            if not self._id2tok:
                with open(os.path.join(self.model_dir, "vocab.json"), "r", encoding="utf-8") as f:
                    vocab = json.load(f)
                self._id2tok = {int(v): k for k, v in vocab.items()}
                tok_path = os.path.join(self.model_dir, "tokenizer.json")
                if os.path.isfile(tok_path):
                    with open(tok_path, "r", encoding="utf-8") as f:
                        tok_json = json.load(f)
                    for at in tok_json.get("added_tokens", []):
                        self._id2tok[int(at["id"])] = at["content"]
            if not self._u2b:
                self._u2b = {v: k for k, v in _bytes_to_unicode().items()}

            prompt_ids = np.array([[0, 2264, 16, 5, 2788, 11, 5, 2274, 6, 19, 3806, 116, 2]], dtype=np.int64)
            self._prompt_embeds = self._embed.run(None, {"input_ids": prompt_ids})[0]
            self._use_cache_name = next((i.name for i in self._decoder.get_inputs() if "use_cache" in i.name), None)
            self.available = True
            return True
        except Exception:
            self.release_model()
            self.available = False
            return False

    def recognize(self, img_bgr_or_pil) -> str:
        if not self.available or img_bgr_or_pil is None:
            return ""
        if not self._ensure_loaded():
            return ""
        if ai_runtime is not None:
            ai_runtime.touch_model_holder(self)
        try:
            if isinstance(img_bgr_or_pil, np.ndarray):
                arr_in = img_bgr_or_pil
                if arr_in.size == 0:
                    return ""
                if arr_in.ndim == 2:
                    rgb = cv2.cvtColor(arr_in, cv2.COLOR_GRAY2RGB)
                elif arr_in.shape[2] == 4:
                    rgb = cv2.cvtColor(arr_in, cv2.COLOR_BGRA2RGB)
                else:
                    rgb = cv2.cvtColor(arr_in, cv2.COLOR_BGR2RGB)
            else:
                rgb = np.asarray(img_bgr_or_pil.convert("RGB"))
                if rgb.size == 0:
                    return ""

            h, w = rgb.shape[:2]
            side = max(h, w)
            pt = (side - h) // 2
            pb = side - h - pt
            pl = (side - w) // 2
            pr = side - w - pl
            sq = cv2.copyMakeBorder(rgb, pt, pb, pl, pr, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            pil = Image.fromarray(sq).resize((self.img_size, self.img_size), Image.Resampling.BICUBIC)
            mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
            std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
            arr = (np.asarray(pil, dtype=np.float32) / 255.0 - mean) / std
            pixel_values = np.transpose(arr, (2, 0, 1))[None, ...]

            img_feats = self._vision.run(None, {"pixel_values": pixel_values})[0]
            inputs_embeds = np.concatenate([img_feats, self._prompt_embeds], axis=1)
            attn_mask = np.ones((1, inputs_embeds.shape[1]), dtype=np.int64)
            enc_hidden = self._encoder.run(None, {"inputs_embeds": inputs_embeds, "attention_mask": attn_mask})[0]

            next_token = np.array([[2]], dtype=np.int64)
            generated = []
            past = {
                f"past_key_values.{i}.{k}": np.zeros((1, 12, 0, 64), dtype=np.float32)
                for i in range(6)
                for k in ("decoder.key", "decoder.value", "encoder.key", "encoder.value")
            }
            for step in range(200):
                dec_emb = self._embed.run(None, {"input_ids": next_token})[0]
                feed = {
                    "encoder_attention_mask": attn_mask,
                    "encoder_hidden_states": enc_hidden,
                    "inputs_embeds": dec_emb,
                    **past,
                }
                if self._use_cache_name:
                    feed[self._use_cache_name] = np.array([step > 0], dtype=np.bool_)
                outs = self._decoder.run(None, feed)
                tid = int(np.argmax(outs[0][0, -1]))
                if tid == 2:
                    break
                generated.append(tid)
                idx_o = 1
                for l in range(6):
                    past[f"past_key_values.{l}.decoder.key"] = outs[idx_o]
                    idx_o += 1
                    past[f"past_key_values.{l}.decoder.value"] = outs[idx_o]
                    idx_o += 1
                    if step == 0:
                        past[f"past_key_values.{l}.encoder.key"] = outs[idx_o]
                        past[f"past_key_values.{l}.encoder.value"] = outs[idx_o + 1]
                    idx_o += 2
                next_token = np.array([[tid]], dtype=np.int64)
                if len(generated) >= 8 and len(set(generated[-8:])) == 1:
                    break
                if len(generated) >= 12 and (
                    generated[-4:] == generated[-8:-4] == generated[-12:-8]
                    or generated[-3:] == generated[-6:-3] == generated[-9:-6] == generated[-12:-9]
                    or generated[-2:] == generated[-4:-2] == generated[-6:-4] == generated[-8:-6]
                ):
                    break

            # استخراج النصوص مع إحداثياتها (<loc_x1><loc_y1>...<loc_x4><loc_y4>) لترتيب الفصوص من اليمين لليسار كالمانغا
            regions = []
            plain_parts = []
            cur_toks = []
            cur_locs = []
            in_locs = False

            def _flush_segment():
                nonlocal cur_toks, cur_locs
                if cur_toks:
                    b = bytes([self._u2b[c] for c in "".join(cur_toks) if c in self._u2b])
                    seg = b.decode("utf-8", errors="replace").strip()
                    if seg:
                        plain_parts.append(seg)
                        if len(cur_locs) >= 4:
                            xs = cur_locs[0::2]
                            ys = cur_locs[1::2]
                            regions.append((seg, float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))))
                cur_toks = []
                cur_locs = []

            for tid in generated:
                tok = self._id2tok.get(tid, "")
                if tok in ("<s>", "</s>", "<pad>"):
                    continue
                if tok.startswith("<loc_") and tok.endswith(">"):
                    in_locs = True
                    try:
                        cur_locs.append(int(tok[5:-1]))
                    except ValueError:
                        pass
                else:
                    if in_locs:
                        _flush_segment()
                        in_locs = False
                    cur_toks.append(tok)
            _flush_segment()

            if regions:
                joined = _order_florence_regions_manga_rtl(regions)
            else:
                joined = " ".join(plain_parts).strip()

            cleaned = clean_and_normalize_english_ocr(joined, from_vlm=True) if joined else ""
            if _is_non_english_noise(cleaned):
                return ""
            return cleaned
        except Exception:
            return ""


class MangaOCROnnx:
    """محرك قراءة النصوص اليابانية للفقاعات (Manga-OCR ONNX) بدون الحاجة إلى PyTorch"""
    _instance = None

    @classmethod
    def get_instance(cls, model_dir=None):
        if cls._instance is None:
            if model_dir is None:
                candidates = []
                if getattr(sys, "frozen", False):
                    exe_dir = os.path.dirname(sys.executable)
                    candidates.append(os.path.join(exe_dir, "models", "manga_ocr"))
                    meipass = getattr(sys, "_MEIPASS", "")
                    if meipass:
                        candidates.append(os.path.join(meipass, "models", "manga_ocr"))
                base_dir = os.path.dirname(os.path.abspath(__file__))
                candidates.append(os.path.join(base_dir, "models", "manga_ocr"))
                candidates.append(os.path.expanduser("~/.cache/Mutarris/models/manga_ocr"))
                model_dir = candidates[0]
                for cand in candidates:
                    if os.path.isdir(cand) and os.path.exists(os.path.join(cand, "vocab.txt")):
                        model_dir = cand
                        break
            cls._instance = cls(model_dir)
        return cls._instance

    def __init__(self, model_dir):
        self.model_dir = model_dir
        self.available = False
        self.vocab = []
        self.encoder = None
        self.decoder = None
        if ort is None:
            return
        vocab_path = os.path.join(model_dir, 'vocab.txt')
        enc_path = os.path.join(model_dir, 'encoder_model.onnx')
        dec_path = os.path.join(model_dir, 'decoder_model.onnx')
        self._enc_path = enc_path
        self._dec_path = dec_path
        if os.path.exists(vocab_path) and os.path.exists(enc_path) and os.path.exists(dec_path):
            with open(vocab_path, 'r', encoding='utf-8') as f:
                self.vocab = [line.rstrip('\n') for line in f]
            self.available = True
            if ai_runtime is not None:
                ai_runtime.register_model_holder(self)
            self._ensure_loaded()

    def is_loaded(self) -> bool:
        return self.encoder is not None or self.decoder is not None

    def release_model(self) -> bool:
        had = self.is_loaded()
        self.encoder = None
        self.decoder = None
        return had

    def _ensure_loaded(self) -> bool:
        if self.encoder is not None and self.decoder is not None:
            return True
        if ort is None or not (os.path.exists(self._enc_path) and os.path.exists(self._dec_path)):
            return False
        try:
            threads = max(1, (os.cpu_count() or 4) - 1)
            if ai_runtime is not None:
                self.encoder, _ = ai_runtime.create_onnx_session(self._enc_path, allow_gpu=True, threads=threads, tag="manga_ocr_enc")
                self.decoder, _ = ai_runtime.create_onnx_session(self._dec_path, allow_gpu=False, threads=threads, tag="manga_ocr_dec")
            else:
                sess_opts = ort.SessionOptions()
                sess_opts.intra_op_num_threads = threads
                self.encoder = ort.InferenceSession(self._enc_path, sess_opts, providers=['CPUExecutionProvider'])
                self.decoder = ort.InferenceSession(self._dec_path, sess_opts, providers=['CPUExecutionProvider'])
            return True
        except Exception:
            self.release_model()
            return False

    def __call__(self, img_bgr_or_pil, ocr_lang="auto"):
        lang_mode = str(ocr_lang or "auto").strip().lower()
        if lang_mode not in ("auto", "jp", "en"):
            lang_mode = "auto"

        # وضع الإنجليزية فقط: لا نُشغّل نموذج اليابانية إطلاقًا (الأولوية لنموذج Florence-2 عالي الدقة)
        if lang_mode == "en":
            en_vlm = EnglishComicOCROnnx.get_instance()
            if en_vlm.available:
                vlm_txt = en_vlm.recognize(img_bgr_or_pil)
                if vlm_txt:
                    return vlm_txt
            latin_ocr = LatinOCROnnx.get_instance()
            latin_txt, latin_score = latin_ocr.recognize(img_bgr_or_pil)
            if latin_txt and latin_score >= 0.30:
                return latin_txt
            return ''

        jp_text = ''
        if self.available and self._ensure_loaded():
            if ai_runtime is not None:
                ai_runtime.touch_model_holder(self)
            if isinstance(img_bgr_or_pil, np.ndarray):
                img_rgb = cv2.cvtColor(img_bgr_or_pil, cv2.COLOR_BGR2RGB)
                pil_img = Image.fromarray(img_rgb)
            else:
                pil_img = img_bgr_or_pil
            img = pil_img.convert('L').convert('RGB').resize((224, 224), Image.Resampling.BILINEAR)
            arr = np.asarray(img, dtype=np.float32) / 255.0
            arr = (arr - 0.5) / 0.5
            arr = np.transpose(arr, (2, 0, 1))[None, ...]

            enc_hidden = self.encoder.run(None, {'pixel_values': arr})[0]
            token_ids = [2]
            for _ in range(160):
                inp_ids = np.array([token_ids], dtype=np.int64)
                logits = self.decoder.run(None, {
                    'input_ids': inp_ids,
                    'encoder_hidden_states': enc_hidden
                })[0]
                next_id = int(np.argmax(logits[0, -1]))
                if next_id == 3:
                    break
                token_ids.append(next_id)
                if len(token_ids) >= 9 and len(set(token_ids[-8:])) == 1:
                    break

            tokens = []
            for tid in token_ids[1:]:
                if 0 <= tid < len(self.vocab):
                    tok = self.vocab[tid]
                    if tok not in ('[PAD]', '[UNK]', '[CLS]', '[SEP]', '[MASK]'):
                        tokens.append(tok.replace('##', ''))
            text = ''.join(tokens)
            text = re.sub(r'\s+', '', text)
            jp_text = jaconv.z2h(text, kana=False, digit=True, ascii=True) if jaconv else text

        # وضع اليابانية فقط: إرجاع نتيجة نموذج اليابانية الصافي دون أي تدخّل
        if lang_mode == "jp":
            return jp_text

        # إذا كان النص علامات ترقيم صافية (! / ? / !! / !? / ...) لا نرسله لنموذج الإنجليزية حتى لا تُقرأ كأرقام أو حروف
        _jp_stripped = re.sub(r"[\s\u3000]+", "", jp_text or "")
        if _jp_stripped and all(ch in "?!？！⁉！？.…・。、" for ch in _jp_stripped):
            return jp_text

        # مساند تلقائي للفقاعات الإنجليزية واللاتينية (ومنع هلوسة التكرار اليابانية تمامًا)
        def _upgrade_en_result(fallback_txt: str) -> str:
            en_vlm = EnglishComicOCROnnx.get_instance()
            if en_vlm.available:
                vlm_txt = en_vlm.recognize(img_bgr_or_pil)
                if vlm_txt and re.search(r'[A-Za-z]', vlm_txt):
                    return vlm_txt
            return fallback_txt

        is_degen = _is_degenerate_jp_ocr(jp_text)
        jp_count = len(_EN_JP_REAL_CHAR_RE.findall(jp_text))
        latin_count = len(re.findall(r'[A-Za-z]', jp_text))
        if (not self.available) or is_degen or jp_count == 0 or (latin_count >= 2 and jp_count <= 2):
            latin_ocr = LatinOCROnnx.get_instance()
            latin_txt, latin_score = latin_ocr.recognize(img_bgr_or_pil)
            if latin_txt and re.search(r'[A-Za-z]', latin_txt) and latin_score >= 0.40:
                return _upgrade_en_result(latin_txt)
            if is_degen:
                return ''
        elif 1 <= jp_count <= 8 and latin_count >= 1:
            latin_ocr = LatinOCROnnx.get_instance()
            latin_txt, latin_score = latin_ocr.recognize(img_bgr_or_pil)
            if latin_txt:
                _, wn_dict = _get_wordninja()
                tokens = re.findall(r"[A-Za-z]+", latin_txt.lower())
                dict_hits = [t for t in tokens if len(t) >= 2 and ((wn_dict and t in wn_dict) or (not wn_dict and len(t) >= 3))]
                alpha_words = [t for t in tokens if len(t) >= 2]
                if (latin_score >= 0.78 and len(dict_hits) >= 1) or (latin_score >= 0.85 and len(alpha_words) >= 2):
                    return _upgrade_en_result(latin_txt)
        return jp_text


def crop_bubble_interior(img_bgr, solid_mask, bx, by, bw, bh):
    """قص النص الداخلي للفقاعة مع مسح حدود الفقاعة السوداء لضمان دقة قراءة Manga-OCR"""
    h_img, w_img = img_bgr.shape[:2]
    x1 = max(0, int(bx))
    y1 = max(0, int(by))
    x2 = min(w_img, int(bx + bw))
    y2 = min(h_img, int(by + bh))
    crop = img_bgr[y1:y2, x1:x2].copy()
    if solid_mask is not None:
        m_crop = solid_mask[y1:y2, x1:x2]
        if m_crop.shape[:2] == crop.shape[:2]:
            k_erode = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            m_inner = cv2.erode(m_crop, k_erode, iterations=1)
            if np.count_nonzero(m_inner) > 50:
                crop[m_inner == 0] = (255, 255, 255)
            else:
                crop[m_crop == 0] = (255, 255, 255)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    dark_y, dark_x = np.where(gray < 200)
    if len(dark_x) > 5 and len(dark_y) > 5:
        pad = 6
        tx1 = max(0, int(np.min(dark_x)) - pad)
        ty1 = max(0, int(np.min(dark_y)) - pad)
        tx2 = min(crop.shape[1], int(np.max(dark_x)) + pad + 1)
        ty2 = min(crop.shape[0], int(np.max(dark_y)) + pad + 1)
        crop = crop[ty1:ty2, tx1:tx2]
    return cv2.copyMakeBorder(crop, 8, 8, 8, 8, cv2.BORDER_CONSTANT, value=(255, 255, 255))


def _create_line_kernel(length, angle_deg):
    ks = max(9, int(length) | 1)
    kern = np.zeros((ks, ks), dtype=np.uint8)
    c = ks // 2
    rad = np.deg2rad(angle_deg)
    dx = int(round(np.cos(rad) * c))
    dy = int(round(np.sin(rad) * c))
    cv2.line(kern, (c - dx, c - dy), (c + dx, c + dy), 1, thickness=2)
    return kern


from functools import cmp_to_key


def detect_ordered_panels_v2(img_bgr):
    """كشف إطارات صفحة المانغا (بما فيها المائلة والطولية) وترتيبها بالترتيب الياباني (يمين-لليسار، أعلى-لأسفل)"""
    H, W = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if len(img_bgr.shape) == 3 else img_bgr
    _, binary = cv2.threshold(gray, 70, 255, cv2.THRESH_BINARY_INV)
    combined = np.zeros_like(binary)
    for angle in [0, 5, -5, 8, -8, 82, -82, 85, -85, 90]:
        length = max(35, int(min(W, H) * 0.06))
        k = np.zeros((length, length), dtype=np.uint8)
        rad = np.deg2rad(angle)
        cx, cy = length // 2, length // 2
        x1 = int(round(cx - (length // 2 - 1) * np.cos(rad)))
        y1 = int(round(cy - (length // 2 - 1) * np.sin(rad)))
        x2 = int(round(cx + (length // 2 - 1) * np.cos(rad)))
        y2 = int(round(cy + (length // 2 - 1) * np.sin(rad)))
        cv2.line(k, (x1, y1), (x2, y2), 1, 1)
        opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, k)
        combined = cv2.bitwise_or(combined, opened)

    contours, _ = cv2.findContours(combined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    raw_panels = []
    for c in contours:
        x, y, w, h = cv2.boundingRect(c)
        if w >= W * 0.12 and h >= H * 0.08 and (w * h) >= (W * H * 0.03):
            raw_panels.append((x, y, w, h, cv2.convexHull(c)))

    panels = []
    for i, (x1, y1, w1, h1, h_c1) in enumerate(raw_panels):
        contained = False
        for j, (x2, y2, w2, h2, h_c2) in enumerate(raw_panels):
            if i != j and (w2 * h2) > (w1 * h1):
                ix1, iy1 = max(x1, x2), max(y1, y2)
                ix2, iy2 = min(x1 + w1, x2 + w2), min(y1 + h1, y2 + h2)
                if ix2 > ix1 and iy2 > iy1:
                    inter = (ix2 - ix1) * (iy2 - iy1)
                    if inter / float(w1 * h1) > 0.70:
                        contained = True
                        break
        if not contained:
            panels.append((x1, y1, w1, h1, h_c1))

    def cmp_panel(a, b):
        ax, ay, aw, ah, _ = a
        bx, by, bw, bh, _ = b
        if ay + ah <= by + 35:
            return -1
        if by + bh <= ay + 35:
            return 1
        acx = ax + aw / 2.0
        bcx = bx + bw / 2.0
        return -1 if acx > bcx else 1

    panels.sort(key=cmp_to_key(cmp_panel))
    return panels


def sort_page_bubbles_panel_aware(img_bgr, bubble_records):
    """ترتيب فقاعات الصفحة وفق الإطارات أولًا ثم من اليمين لليسار ومن الأعلى للأسفل داخل كل إطار"""
    H, W = img_bgr.shape[:2]
    panels = detect_ordered_panels_v2(img_bgr)
    assigned = {i: [] for i in range(len(panels) + 1)}

    for b in bubble_records:
        bx, by, bw, bh = int(b['bx']), int(b['by']), int(b['bw']), int(b['bh'])
        # استبعاد أرقام الصفحات الصغيرة الملتصقة بحافة الورقة الخارجية
        if (by <= 2 or bx <= 2 or bx + bw >= W - 2) and bw < 50 and bh < 65:
            continue
        cx, cy = float(b['cx']), float(b['cy'])
        best_p = len(panels)
        best_d = -1e9
        for pi, (px, py, pw, ph, hull) in enumerate(panels):
            d = cv2.pointPolygonTest(hull, (cx, cy), True)
            if d >= -8.0:
                best_p = pi
                break
            if d > best_d:
                best_d = d
                best_p = pi
        assigned[best_p].append(b)

    def cmp_b(a, b):
        ax, ay, aw, ah = a['bx'], a['by'], a['bw'], a['bh']
        bx, by, bw, bh = b['bx'], b['by'], b['bw'], b['bh']
        h_ov = max(0, min(ax + aw, bx + bw) - max(ax, bx))
        if ay + ah <= by + 10 and h_ov > min(aw, bw) * 0.25:
            return -1
        if by + bh <= ay + 10 and h_ov > min(aw, bw) * 0.25:
            return 1
        acx, bcx = ax + aw / 2.0, bx + bw / 2.0
        if abs(acx - bcx) > 20:
            return -1 if acx > bcx else 1
        return -1 if ay < by else 1

    sorted_bubbles = []
    for pi in range(len(panels) + 1):
        grp = assigned[pi]
        grp.sort(key=cmp_to_key(cmp_b))
        sorted_bubbles.extend(grp)
    return sorted_bubbles


def find_overlapping_ar_subs(ar_subs, start_ms, end_ms):
    dur = max(1, end_ms - start_ms)
    matched = []
    for ar in ar_subs:
        if ar.get('is_namecard'):
            continue
        ar_dur = max(1, ar['end'] - ar['start'])
        inter = max(0, min(end_ms, ar['end']) - max(start_ms, ar['start']))
        if inter >= 450 or (inter / float(ar_dur)) >= 0.30 or (inter / float(dur)) >= 0.35:
            matched.append(ar)
    if not matched:
        mid = (start_ms + end_ms) / 2.0
        best_ar = None
        best_d = 1200.0
        for ar in ar_subs:
            if ar.get('is_namecard'):
                continue
            if ar['start'] - 800 <= mid <= ar['end'] + 800:
                ar_mid = (ar['start'] + ar['end']) / 2.0
                d = abs(mid - ar_mid)
                if d < best_d:
                    best_d = d
                    best_ar = ar
        if best_ar is not None:
            matched.append(best_ar)
    return matched


def inject_manga_expressions(ar_text, manga_jp):
    if not ar_text:
        return ar_text
    out = ar_text.strip()
    if len(manga_jp) > 10 and re.match(r'^(?:オッホン|オルホン|オルルボン)', manga_jp):
        if 'احم' not in out and 'كح' not in out:
            out = 'احم... ' + out
    syms = extract_expressive_symbols(manga_jp)
    for sym in syms:
        if sym not in out:
            out = out + ' ' + sym
    return out


_TRANSLATION_CACHE = {}
_TRANSLATION_CACHE_PATH = os.path.expanduser("~/.config/Mutarris/translation_suggestions_cache.json")
try:
    if os.path.exists(_TRANSLATION_CACHE_PATH):
        with open(_TRANSLATION_CACHE_PATH, "r", encoding="utf-8") as _f_tc:
            _loaded_tc = json.load(_f_tc)
            if isinstance(_loaded_tc, dict):
                _TRANSLATION_CACHE.update(_loaded_tc)
except Exception:
    pass


def _save_translation_cache():
    try:
        os.makedirs(os.path.dirname(_TRANSLATION_CACHE_PATH), exist_ok=True)
        tmp_tc = _TRANSLATION_CACHE_PATH + ".tmp"
        with open(tmp_tc, "w", encoding="utf-8") as _f_tc:
            json.dump(_TRANSLATION_CACHE, _f_tc, ensure_ascii=False, indent=2)
        os.replace(tmp_tc, _TRANSLATION_CACHE_PATH)
    except Exception:
        pass


def match_autofill_short_expression(jp_text):
    """مطابقة التعبيرات القصيرة المتكررة فقط (للصفوف الفارغة عند الضغط على زر «ملء تلقائي»)."""
    if not jp_text:
        return None
    s = str(jp_text).strip().strip('「」『』“”"\' ')
    if not s or len(s) > 14:
        return None
    has_q = ('?' in s or '？' in s)
    has_e = ('!' in s or '！' in s)
    has_both = has_q and has_e
    core = re.sub(r'^[…・\.。、,!?！？~〜～ー―—\s\u3000]+|[…・\.。、,!?！？~〜～ー―—\s\u3000]+$', '', s)
    if not core:
        return None
    core_h = _kata_to_hira_safe(core)
    core_compact = re.sub(r'[、,…・\.\s\u3000ー―—~〜～]+', '', core_h)
    if not core_compact:
        return None

    if core_compact in ('え', 'えっ', 'えぇ', 'ええ') and has_q:
        return 'ماذا؟!' if has_both else 'ماذا؟'
    if core_compact in ('なに', '何', 'なっ'):
        if has_both or has_e:
            return 'ماذا؟!'
        if has_q:
            return 'ماذا؟'
    if core_compact in ('おい', 'おおい') and not has_q:
        return 'مهلًا!'
    if core_compact in ('待って', 'あ待って', 'まって', 'あまって') and not has_q:
        return 'انتظر!'
    if core_compact in ('うん', 'うんうん') and not has_q:
        return 'أجل'
    if core_compact in ('はい', 'はーい') and not has_q:
        return 'نعم'
    if core_compact == 'いえいえ':
        return 'لا، لا بأس...'
    if core_compact in ('まさか', 'ままさか'):
        return 'أيعقل...!'
    if core_compact in ('くそ', 'くそっ'):
        return 'تبًا!'
    if core_compact in ('ん', 'んん', 'んっ') and has_q:
        return 'همم؟'
    if core_compact in ('はぁ', 'はあ', 'ははぁ', 'ははあ') and not has_q:
        return 'لهث'
    if core_compact in ('は', 'はぁ', 'はあ', 'はっ', 'ふぁ') and has_q:
        return 'هاه؟'
    return None


def suggest_manga_translation(jp_text):
    """
    اقتراح ترجمة عربية ذكية لفقاعة مانغا:
    1. فحص قاموس المؤثرات والتنهدات والأصوات البشرية (SFX).
    2. فحص قاموس التعجبات والتفاعلات الشهيرة في المانغا وحوارات الشخصيات.
    3. الاتصال بمحركات الترجمة السحابية المتعددة (clients5 + gtx + MyMemory) لتفادي حظر HTTP 429.
    """
    if not jp_text:
        return ''
    jp_clean = jp_text.strip()
    if not jp_clean:
        return ''
    if jp_clean in _TRANSLATION_CACHE and _TRANSLATION_CACHE[jp_clean]:
        return _TRANSLATION_CACHE[jp_clean]

    core_punct_stripped = re.sub(r'[…\.!\?？！。、]+$', '', jp_clean).strip()
    for d in (VOCAL_SFX_DICT, MANGA_EXPRESSIONS_DICT):
        if jp_clean in d:
            res = inject_manga_expressions(d[jp_clean], jp_clean)
            _TRANSLATION_CACHE[jp_clean] = res
            return res
        if core_punct_stripped in d:
            res = inject_manga_expressions(d[core_punct_stripped], jp_clean)
            _TRANSLATION_CACHE[jp_clean] = res
            return res
        for k, v in d.items():
            if k == core_punct_stripped or (len(k) >= 2 and k in jp_clean and len(jp_clean) <= len(k) + 3):
                res = inject_manga_expressions(v, jp_clean)
                _TRANSLATION_CACHE[jp_clean] = res
                return res

    import urllib.request, urllib.parse

    if re.search(r'[\u3040-\u30ff\u4e00-\u9fff]', jp_clean):
        _src_lang = 'ja'
    elif re.search(r'[A-Za-z]', jp_clean):
        _src_lang = 'en'
    else:
        _src_lang = 'auto'

    # المحرك 1: clients5.google.com (سريع ولا يخضع لحظر 429 الخاص بـ gtx)
    try:
        url1 = f'https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl={_src_lang}&tl=ar&q={urllib.parse.quote(jp_clean)}'
        req1 = urllib.request.Request(url1, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) Chrome/122.0.0.0'})
        with urllib.request.urlopen(req1, timeout=4.5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            trans = ''
            if isinstance(data, list) and data:
                if isinstance(data[0], str):
                    trans = ' '.join(str(x) for x in data if x).strip()
                elif isinstance(data[0], list):
                    trans = ''.join(str(p[0]) for p in data[0] if p and p[0]).strip()
            if trans:
                trans = inject_manga_expressions(trans, jp_clean)
                _TRANSLATION_CACHE[jp_clean] = trans
                _save_translation_cache()
                return trans
    except Exception:
        pass

    # المحرك 2: translate.googleapis.com (client=gtx)
    try:
        url2 = f'https://translate.googleapis.com/translate_a/single?client=gtx&sl={_src_lang}&tl=ar&dt=t&q={urllib.parse.quote(jp_clean)}'
        req2 = urllib.request.Request(url2, headers={'User-Agent': 'Mozilla/5.0 (Mutarris Translator)'})
        with urllib.request.urlopen(req2, timeout=4.0) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            parts = []
            if data and isinstance(data, list) and len(data) > 0 and isinstance(data[0], list):
                for p in data[0]:
                    if p and len(p) > 0 and p[0]:
                        parts.append(p[0])
            trans = ''.join(parts).strip()
            if trans:
                trans = inject_manga_expressions(trans, jp_clean)
                _TRANSLATION_CACHE[jp_clean] = trans
                _save_translation_cache()
                return trans
    except Exception:
        pass

    # المحرك 3: MyMemory API كبديل احتياطي ثالث
    try:
        url3 = f'https://api.mymemory.translated.net/get?q={urllib.parse.quote(jp_clean)}&langpair=ja|ar'
        req3 = urllib.request.Request(url3, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req3, timeout=4.5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            trans = (data.get('responseData', {}) or {}).get('translatedText', '').strip()
            if trans and 'MYMEMORY WARNING' not in trans.upper():
                trans = inject_manga_expressions(trans, jp_clean)
                _TRANSLATION_CACHE[jp_clean] = trans
                _save_translation_cache()
                return trans
    except Exception:
        pass

    return ''


def _split_multispeaker_cc_subs(jp_subs):
    """
    تقسيم سطور ترجمة الأنمي اليابانية (CC) التي تجمع متحدثَين أو أكثر في بطاقة زمنية واحدة
    (مثل: （蘭）そうね \\n （コナン）あっ もしかして—)
    إلى سطور متتابعة بتوقيت نسبي حتى لا تطغى جملة المتحدث الثاني على فقاعة المتحدث الأول القصيرة.
    """
    if not jp_subs:
        return jp_subs
    speaker_hdr_re = re.compile(r'^\s*[（\(][^）\)]{1,24}[）\)]\s*(.*)$')
    out = []
    for s in jp_subs:
        raw_txt = s.get('text') or ''
        lines = [ln.strip() for ln in raw_txt.splitlines() if ln.strip()]
        if len(lines) < 2:
            ns = dict(s)
            ns['idx'] = len(out)
            out.append(ns)
            continue

        turns = []
        for ln in lines:
            if speaker_hdr_re.match(ln):
                if turns and normalize_jp_for_match(turns[-1]):
                    turns.append(ln)
                elif turns:
                    turns[-1] = turns[-1] + '\n' + ln
                else:
                    turns.append(ln)
            else:
                if turns:
                    turns[-1] = turns[-1] + '\n' + ln
                else:
                    turns.append(ln)

        weights = [len(normalize_jp_for_match(t)) for t in turns]
        if len(turns) < 2 or sum(1 for w in weights if w > 0) < 2:
            ns = dict(s)
            ns['idx'] = len(out)
            out.append(ns)
            continue

        valid_turns = [(t, max(1, w)) for t, w in zip(turns, weights) if w > 0]
        s_ms = int(s.get('start', 0))
        e_ms = int(s.get('end', s_ms))
        dur = max(0, e_ms - s_ms)
        total_w = float(sum(w for _, w in valid_turns)) or 1.0
        cur_ms = s_ms
        for t_idx, (t_txt, w) in enumerate(valid_turns):
            if t_idx == len(valid_turns) - 1:
                nxt_ms = e_ms
            else:
                nxt_ms = cur_ms + int(round(dur * (w / total_w)))
            ns = dict(s)
            ns['idx'] = len(out)
            ns['start'] = cur_ms
            ns['end'] = max(cur_ms, nxt_ms)
            ns['text'] = t_txt
            out.append(ns)
            cur_ms = nxt_ms
    return out


def _merge_duplicate_cc_subs(jp_subs, max_gap_ms=150):
    """
    دمج بطاقات CC اليابانية المتلاصقة ذات النص المنطوق المتطابق تمامًا
    (شائع في ترجمات Amazon Prime CC حين يظهر أو يختفي مؤثر صوتي متزامن فيقسم السطر الواحد إلى بطاقتين متتاليتين).
    """
    if not jp_subs:
        return jp_subs
    out = []
    for s in jp_subs:
        ns = dict(s)
        norm = normalize_jp_for_match(ns.get('text', ''))
        merged = False
        if norm:
            s_start = int(ns.get('start', 0))
            s_end = int(ns.get('end', s_start))
            for back in range(1, min(4, len(out)) + 1):
                prev = out[-back]
                prev_norm = normalize_jp_for_match(prev.get('text', ''))
                if prev_norm != norm:
                    continue
                p_start = int(prev.get('start', 0))
                p_end = int(prev.get('end', p_start))
                if s_start <= p_end + max_gap_ms and s_end >= p_start:
                    prev['start'] = min(p_start, s_start)
                    prev['end'] = max(p_end, s_end)
                    merged = True
                    break
        if not merged:
            out.append(ns)
    for idx, item in enumerate(out):
        item['idx'] = idx
    return out


def _trim_span_edge_noise(jp_subs, k_start, span_len):
    """إزالة أسطر المؤثرات الصوتية غير المنطوقة (مثل '（携帯電話の操作音）') من طرفي النطاق."""
    while span_len > 1 and not normalize_jp_for_match(jp_subs[k_start]['text']):
        k_start += 1
        span_len -= 1
    while span_len > 1 and not normalize_jp_for_match(jp_subs[k_start + span_len - 1]['text']):
        span_len -= 1
    return k_start, span_len


def build_manga_only_results(chapter_data):
    """
    بناء صفوف جدول الترجمة مباشرة من فقاعات الفصل دون ملفات ترجمة للحلقة:
    تُعرض كل فقاعة بنصها الأصلي وبحالة MANGA_ONLY ("غير موجود في الأنمي").
    """
    results = []
    for p_str in sorted(chapter_data.keys(), key=lambda x: int(x) if str(x).isdigit() else 999):
        p_val = int(p_str) if str(p_str).isdigit() else p_str
        for b_i, b in enumerate(chapter_data[p_str] or []):
            m_jp_raw = (b.get('jp_text') or '').replace('\n', ' ').strip()
            results.append({
                'page': p_val,
                'file_path': b.get('file_path', ''),
                'bubble_idx': b.get('bubble_idx', b_i + 1),
                'bbox': b.get('bbox'),
                'box_rect': b.get('box_rect'),
                'poly_pts': b.get('poly_pts'),
                'is_inverted': b.get('is_inverted', False),
                'needs_bleach': b.get('needs_bleach', True),
                'needs_inpaint': bool(b.get('needs_inpaint', False)),
                'is_free_text': bool(b.get('is_free_text', False)),
                'is_screentone': bool(b.get('is_screentone', False)),
                'bubble_shape': b.get('bubble_shape', 'oval'),
                'manga_jp': m_jp_raw,
                'anime_jp': '—',
                'anime_ar': '',
                'score': 0.0,
                'status': 'MANGA_ONLY',
                'ar_nums': [],
                'jp_nums': [],
                'manga_jp_html': format_diff_rich_html(m_jp_raw, [False] * len(m_jp_raw)) if m_jp_raw else '<span style="color:#78909c;">—</span>',
                'anime_jp_html': '<span style="color:#78909c;">—</span>',
                'has_diff': False,
            })
    return results


def align_chapter_to_episode(chapter_data, jp_subs, ar_subs, page_meta=None):
    """
    المطابقة الشاملة بين فقاعات الفصل وملفي الترجمة اليابانية والعربية للحلقة.
    تُرجع قائمة قواميس لكل فقاعة تحتوي على النصوص، نسبة التطابق، وأقنعة الفوارق الحمراء.
    """
    all_bubbles = []
    for p_str in sorted(chapter_data.keys(), key=lambda x: int(x) if str(x).isdigit() else 999):
        for b in chapter_data[p_str]:
            jp_t = (b.get('jp_text') or '').strip()
            if jp_t and not normalize_jp_for_match(jp_t) and _JP_PURE_DOTS_RE.match(jp_t):
                continue
            b_copy = dict(b)
            b_copy['page'] = int(p_str) if str(p_str).isdigit() else p_str
            all_bubbles.append(b_copy)

    if not all_bubbles:
        return []
    if not jp_subs:
        return build_manga_only_results(chapter_data)

    jp_subs, ar_subs = _sync_parallel_txt_timings(jp_subs, ar_subs)
    jp_subs = _split_multispeaker_cc_subs(jp_subs)
    jp_subs = _merge_duplicate_cc_subs(jp_subs)
    ar_subs, _auto_shift_ms = sync_jp_ar_subtitles(jp_subs, ar_subs)

    long_start_bubbles = [b for b in all_bubbles[:15] if len(normalize_jp_for_match(b.get('jp_text', ''))) >= 6][:5]
    best_start_idx = 0
    best_start_score = -1.0
    if long_start_bubbles and len(jp_subs) > 10:
        for k in range(len(jp_subs) - 10):
            window_txt = ' '.join(s['text'] for s in jp_subs[k:k+10])
            sc = sum(jp_similarity(b['jp_text'], window_txt) for b in long_start_bubbles)
            if sc > best_start_score:
                best_start_score = sc
                best_start_idx = k

    cur_jp_idx = max(0, best_start_idx - 2)
    used_jp_indices = set()
    results = []
    i = 0
    n_b = len(all_bubbles)

    def _span_has_used(k_start, span_len):
        return any((k_start + offset) in used_jp_indices for offset in range(span_len))

    _jp_has_spoken = [bool(normalize_jp_for_match(s['text'])) for s in jp_subs]

    def _spoken_sub_count(k_start, span_len):
        return sum(1 for j in range(k_start, k_start + span_len) if _jp_has_spoken[j])

    def _span_edges_spoken(k_start, span_len):
        return span_len >= 1 and _jp_has_spoken[k_start] and _jp_has_spoken[k_start + span_len - 1]

    def _dist_penalty(k_start):
        if k_start < cur_jp_idx:
            return 0.06 * (cur_jp_idx - k_start)
        d = k_start - cur_jp_idx
        return 0.004 * d if d <= 2 else (0.008 + 0.012 * (d - 2))

    def _split_part_ok(b_jp_part, a_jp_part, base_min=0.52):
        bk = normalize_jp_kana(b_jp_part)
        ak = normalize_jp_kana(a_jp_part)
        if not bk or not ak:
            return False
        sv = jp_similarity(b_jp_part, a_jp_part)
        if len(bk) <= 1:
            return (sv >= 0.85) and (bk == ak or (ak.startswith(bk) and len(ak) <= 2))
        if len(bk) <= 4:
            return sv >= 0.72
        return sv >= base_min

    def _merged_span_edges_valid(b_jp_txt, k_start, span_len, cur_bubble_idx):
        if span_len <= 1:
            return True
        span_txt = ' '.join(s['text'] for s in jp_subs[k_start:k_start + span_len])
        sc_all = full_span_similarity(b_jp_txt, span_txt)
        trim_tail_txt = ' '.join(s['text'] for s in jp_subs[k_start:k_start + span_len - 1])
        trim_head_txt = ' '.join(s['text'] for s in jp_subs[k_start + 1:k_start + span_len])
        if sc_all < full_span_similarity(b_jp_txt, trim_tail_txt) + 0.025:
            return False
        if sc_all < full_span_similarity(b_jp_txt, trim_head_txt) + 0.025:
            return False
        bk = normalize_jp_kana(b_jp_txt)
        head_txt = jp_subs[k_start]['text']
        tail_txt = jp_subs[k_start + span_len - 1]['text']
        for edge_txt in (head_txt, tail_txt):
            ek = normalize_jp_kana(edge_txt)
            lcs = (
                SequenceMatcher(None, bk, ek).find_longest_match(0, len(bk), 0, len(ek)).size
                if (bk and ek) else 0
            )
            if ek and lcs < min(3, len(ek)) and jp_similarity(edge_txt, b_jp_txt) < 0.48:
                return False
        for nxt_b in all_bubbles[cur_bubble_idx + 1 : min(n_b, cur_bubble_idx + 4)]:
            nb_jp = nxt_b.get('jp_text', '')
            if not nb_jp:
                continue
            nb_sim = full_span_similarity(nb_jp, tail_txt)
            if nb_sim >= 0.72 and nb_sim > jp_similarity(tail_txt, b_jp_txt) + 0.25:
                return False
        return True

    while i < n_b:
        b = all_bubbles[i]
        b_jp = b.get('jp_text', '')
        b_clean = normalize_jp_for_match(b_jp)
        b_kana = normalize_jp_kana(b_jp)

        # 1. فحص ما إذا كانت الفقاعة الحالية والتي تليها تشتركان في سطر أنمي واحد (تقسيم 1:2)
        if i + 1 < n_b:
            b_next = all_bubbles[i + 1]
            b_next_jp = b_next.get('jp_text', '')
            b_next_kana = normalize_jp_kana(b_next_jp)
            combined_manga_jp = b_jp + b_next_jp

            best_single_sc = 0.0
            best_single_span = None
            for k in range(max(0, cur_jp_idx - 2), min(len(jp_subs), cur_jp_idx + 16)):
                for L in range(1, 5):
                    if k + L <= len(jp_subs) and _span_edges_spoken(k, L) and not _span_has_used(k, L):
                        span_txt = ' '.join(s['text'] for s in jp_subs[k:k+L])
                        sp_cnt = _spoken_sub_count(k, L)
                        sc = full_span_similarity(b_jp, span_txt) - 0.022 * max(0, sp_cnt - 1) - _dist_penalty(k)
                        if sc > best_single_sc:
                            best_single_sc = sc
                            best_single_span = (k, L)

            best_pair_sc = 0.0
            best_pair_span = None
            for k in range(max(0, cur_jp_idx - 2), min(len(jp_subs), cur_jp_idx + 16)):
                for L in range(1, 5):
                    if k + L <= len(jp_subs) and _span_edges_spoken(k, L) and not _span_has_used(k, L):
                        span_txt = ' '.join(s['text'] for s in jp_subs[k:k+L])
                        sp_cnt = _spoken_sub_count(k, L)
                        sc = full_span_similarity(combined_manga_jp, span_txt) - 0.015 * max(0, sp_cnt - 1) - _dist_penalty(k)
                        if sc > best_pair_sc:
                            best_pair_sc = sc
                            best_pair_span = (k, L)

            prefix_pair_match = False
            if best_pair_span is not None and 1 <= len(b_kana) <= 5 and len(b_next_kana) >= 3:
                pk, pL = best_pair_span
                span_raw_p = ' '.join(strip_cc_annotations(s['text']).replace('\n', ' ').strip() for s in jp_subs[pk:pk+pL])
                span_kana = normalize_jp_kana(span_raw_p)
                if len(b_kana) == 1:
                    p_parts_chk = split_jp_by_bubbles(span_raw_p, [b_jp, b_next_jp])
                    p0_k = normalize_jp_kana(p_parts_chk[0]) if p_parts_chk else ''
                    if (
                        len(p0_k) <= 2
                        and p0_k.startswith(b_kana)
                        and span_kana.startswith(b_kana)
                        and b_next_kana.startswith(b_kana)
                        and best_pair_sc >= 0.68
                        and best_single_sc < 0.60
                    ):
                        prefix_pair_match = True
                elif span_kana.startswith(b_kana[:max(2, len(b_kana))]) and best_pair_sc >= 0.68 and best_single_sc < 0.60:
                    prefix_pair_match = True

            same_ar_target = False
            if best_single_span is not None and best_single_sc >= 0.55:
                k1, L1 = best_single_span
                ar1 = find_overlapping_ar_subs(ar_subs, jp_subs[k1]['start'], jp_subs[k1+L1-1]['end'])
                best_n_sc = 0.0
                best_n_span = None
                for k2 in range(max(0, k1), min(len(jp_subs), k1 + 4)):
                    for L2 in range(1, 4):
                        if k2 + L2 <= len(jp_subs) and not _span_has_used(k2, L2):
                            sp_cnt2 = _spoken_sub_count(k2, L2)
                            sc2 = full_span_similarity(b_next_jp, ' '.join(s['text'] for s in jp_subs[k2:k2+L2])) - 0.022 * max(0, sp_cnt2 - 1)
                            if sc2 > best_n_sc:
                                best_n_sc = sc2
                                best_n_span = (k2, L2)
                if best_n_span and best_n_sc >= 0.55:
                    k2, L2 = best_n_span
                    ar2 = find_overlapping_ar_subs(ar_subs, jp_subs[k2]['start'], jp_subs[k2+L2-1]['end'])
                    if ar1 and ar2 and [a['num'] for a in ar1] == [a['num'] for a in ar2]:
                        same_ar_target = True
                        best_pair_span = (min(k1, k2), max(k1 + L1, k2 + L2) - min(k1, k2))
                        best_pair_sc = max(best_pair_sc, (best_single_sc + best_n_sc) / 2.0)

            # كشف سطر أنمي واحد يجمع الفقاعة الحالية وجزءًا مختصرًا/مُعاد صياغته من الفقاعة التالية
            leftover_pair_match = False
            if best_single_span is not None and best_single_sc >= 0.50 and not same_ar_target:
                k1, L1 = best_single_span
                span_subs_1 = jp_subs[k1:k1+L1]
                jp_raw_1 = ' '.join(strip_cc_annotations(s['text']).replace('\n', ' ').strip() for s in span_subs_1)
                parts_1 = split_jp_by_bubbles(jp_raw_1, [b_jp, b_next_jp])
                if len(parts_1) == 2 and parts_1[0] and parts_1[1]:
                    full_before_1 = full_span_similarity(b_jp, jp_raw_1)
                    full_p1 = full_span_similarity(b_jp, parts_1[0])
                    sim_p1 = jp_similarity(b_jp, parts_1[0])
                    sim_p2 = jp_similarity(b_next_jp, parts_1[1])
                    p2_k = normalize_jp_kana(parts_1[1])
                    lcs_p2 = (
                        SequenceMatcher(None, b_next_kana, p2_k).find_longest_match(0, len(b_next_kana), 0, len(p2_k)).size
                        if (b_next_kana and p2_k) else 0
                    )
                    best_after_sc = 0.0
                    for k2 in range(k1 + L1, min(len(jp_subs), k1 + L1 + 3)):
                        for L2 in range(1, 3):
                            if k2 + L2 <= len(jp_subs) and not _span_has_used(k2, L2):
                                sc_a = full_span_similarity(b_next_jp, ' '.join(s['text'] for s in jp_subs[k2:k2+L2]))
                                if sc_a > best_after_sc:
                                    best_after_sc = sc_a
                    if (
                        full_p1 >= full_before_1 + 0.08
                        and _split_part_ok(b_jp, parts_1[0], base_min=0.65)
                        and _split_part_ok(b_next_jp, parts_1[1], base_min=0.38 if lcs_p2 >= 3 else 0.52)
                        and ((sim_p2 >= 0.38 and lcs_p2 >= 3) or sim_p2 >= 0.52)
                        and best_after_sc < max(0.55, sim_p2 + 0.12)
                    ):
                        leftover_pair_match = True
                        best_pair_span = (k1, L1)
                        best_pair_sc = max(best_pair_sc, (sim_p1 + sim_p2) / 2.0)

            pair_parts_valid = False
            jp_parts_tmp = []
            if best_pair_span:
                pk, pL = best_pair_span
                span_subs_tmp = jp_subs[pk:pk+pL]
                jp_raw_tmp = ' '.join(strip_cc_annotations(s['text']).replace('\n', ' ').strip() for s in span_subs_tmp)
                jp_parts_tmp = split_jp_by_bubbles(jp_raw_tmp, [b_jp, b_next_jp])
                p2_tmp = jp_parts_tmp[1] if len(jp_parts_tmp) > 1 else ''
                if ((_split_part_ok(b_jp, jp_parts_tmp[0], base_min=0.52) or prefix_pair_match) and _split_part_ok(b_next_jp, p2_tmp, base_min=0.52)) or leftover_pair_match:
                    pair_parts_valid = True

            # لا تدمج سطرين مستقلين تمامًا بترجمتين عربيتين منفصلتين في SPLIT_1/SPLIT_2
            independent_separate_subs = False
            if best_pair_span and pair_parts_valid and not same_ar_target and not leftover_pair_match:
                pk, pL = best_pair_span
                if pL >= 2 and len(jp_parts_tmp) == 2:
                    split_full_sum = (
                        full_span_similarity(b_jp, jp_parts_tmp[0])
                        + full_span_similarity(b_next_jp, jp_parts_tmp[1])
                    )
                    req_l = 0.68 if len(b_clean) <= 4 else 0.58
                    req_r = 0.68 if len(normalize_jp_for_match(b_next_jp)) <= 4 else 0.58
                    for cut in range(1, pL):
                        left_txt = ' '.join(s['text'] for s in jp_subs[pk:pk+cut])
                        right_txt = ' '.join(s['text'] for s in jp_subs[pk+cut:pk+pL])
                        sc_l = full_span_similarity(b_jp, left_txt)
                        sc_r = full_span_similarity(b_next_jp, right_txt)
                        if sc_l >= req_l and sc_r >= req_r and (sc_l + sc_r) >= split_full_sum - 0.08:
                            ar_l = find_overlapping_ar_subs(ar_subs, jp_subs[pk]['start'], jp_subs[pk+cut-1]['end'])
                            ar_r = find_overlapping_ar_subs(ar_subs, jp_subs[pk+cut]['start'], jp_subs[pk+pL-1]['end'])
                            if ar_l and ar_r and set(a['num'] for a in ar_l).isdisjoint(set(a['num'] for a in ar_r)):
                                independent_separate_subs = True
                                break

            if best_pair_span and pair_parts_valid and not independent_separate_subs and (
                (best_pair_sc >= 0.65 and best_pair_sc > best_single_sc + 0.08)
                or prefix_pair_match
                or same_ar_target
                or leftover_pair_match
            ):
                pk, pL = _trim_span_edge_noise(jp_subs, *best_pair_span)
                span_subs = jp_subs[pk:pk+pL]
                start_ms, end_ms = span_subs[0]['start'], span_subs[-1]['end']
                ar_matched = find_overlapping_ar_subs(ar_subs, start_ms, end_ms)
                ar_combined = '\n'.join(a['text'] for a in ar_matched)

                w1 = max(1, len(normalize_jp_for_match(b_jp)))
                w2 = max(1, len(normalize_jp_for_match(b_next_jp)))
                ar_parts = split_arabic_proportionally(ar_combined, [w1, w2])

                jp_raw_combined = ' '.join(strip_cc_annotations(s['text']).replace('\n', ' ').strip() for s in span_subs)
                jp_parts = split_jp_by_bubbles(jp_raw_combined, [b_jp, b_next_jp])
                sc_pct = round(min(100.0, max(best_pair_sc, jp_similarity(combined_manga_jp, jp_raw_combined)) * 100.0), 1)
                ar_nums = [a['num'] for a in ar_matched]
                jp_nums = [s['idx'] for s in span_subs]

                results.append({
                    'page': b['page'],
                    'file_path': b.get('file_path', ''),
                    'bubble_idx': b['bubble_idx'],
                    'bbox': b.get('bbox'),
                    'box_rect': b.get('box_rect'),
                    'poly_pts': b.get('poly_pts'),
                    'is_inverted': b.get('is_inverted', False),
                    'needs_bleach': b.get('needs_bleach', True),
                    'needs_inpaint': bool(b.get('needs_inpaint', False)),
                    'is_free_text': bool(b.get('is_free_text', False)),
                    'is_screentone': bool(b.get('is_screentone', False)),
                    'bubble_shape': b.get('bubble_shape', 'oval'),
                    'manga_jp': b_jp,
                    'anime_jp': jp_parts[0],
                    'anime_ar': inject_manga_expressions(ar_parts[0], b_jp),
                    'score': sc_pct,
                    'status': 'SPLIT_1',
                    'ar_nums': ar_nums,
                    'jp_nums': jp_nums
                })
                results.append({
                    'page': b_next['page'],
                    'file_path': b_next.get('file_path', ''),
                    'bubble_idx': b_next['bubble_idx'],
                    'bbox': b_next.get('bbox'),
                    'box_rect': b_next.get('box_rect'),
                    'poly_pts': b_next.get('poly_pts'),
                    'is_inverted': b_next.get('is_inverted', False),
                    'needs_bleach': b_next.get('needs_bleach', True),
                    'needs_inpaint': bool(b_next.get('needs_inpaint', False)),
                    'is_free_text': bool(b_next.get('is_free_text', False)),
                    'is_screentone': bool(b_next.get('is_screentone', False)),
                    'bubble_shape': b_next.get('bubble_shape', 'oval'),
                    'manga_jp': b_next_jp,
                    'anime_jp': jp_parts[1] if len(jp_parts) > 1 else jp_raw_combined,
                    'anime_ar': inject_manga_expressions(ar_parts[1] if len(ar_parts) > 1 else '', b_next_jp),
                    'score': sc_pct,
                    'status': 'SPLIT_2',
                    'ar_nums': ar_nums,
                    'jp_nums': jp_nums
                })
                used_jp_indices.update(range(pk, pk + pL))
                cur_jp_idx = max(cur_jp_idx, pk + pL)
                i += 2
                continue

        # 2. المطابقة المباشرة أو دمج عدة أسطر أنمي (1..5) لفقاعة واحدة
        best_sc = 0.0
        best_span = None
        if len(b_clean) <= 4:
            for k in range(cur_jp_idx, min(len(jp_subs), cur_jp_idx + 4)):
                if not _span_edges_spoken(k, 1) or _span_has_used(k, 1):
                    continue
                sc = full_span_similarity(b_jp, jp_subs[k]['text']) - 0.01 * max(0, k - cur_jp_idx)
                if sc > best_sc:
                    best_sc = sc
                    best_span = (k, 1)
            min_thresh = 0.68
        else:
            def _has_lookahead_anchor(k_after):
                if k_after >= len(jp_subs):
                    return False
                for step_la in (1, 2):
                    if i + step_la >= n_b:
                        break
                    la_jp = all_bubbles[i + step_la].get('jp_text', '')
                    if len(normalize_jp_for_match(la_jp)) < 4:
                        continue
                    for ka in range(k_after, min(len(jp_subs), k_after + 6)):
                        for La in (1, 2):
                            if ka + La <= len(jp_subs) and _span_edges_spoken(ka, La) and not _span_has_used(ka, La):
                                la_txt = ' '.join(s['text'] for s in jp_subs[ka:ka+La])
                                if full_span_similarity(la_jp, la_txt) >= 0.56 or jp_similarity(la_jp, la_txt) >= 0.62:
                                    return True
                return False

            for k in range(max(0, cur_jp_idx - 2), min(len(jp_subs), cur_jp_idx + 18)):
                for L in range(1, 6):
                    if k + L <= len(jp_subs) and _span_edges_spoken(k, L) and not _span_has_used(k, L):
                        if L > 1 and not _merged_span_edges_valid(b_jp, k, L, i):
                            continue
                        span_txt = ' '.join(s['text'] for s in jp_subs[k:k+L])
                        sc_full = full_span_similarity(b_jp, span_txt)
                        sc_part = jp_similarity(b_jp, span_txt) if L == 1 else sc_full
                        raw_sc = max(sc_full, sc_part * 0.90)
                        dist_fwd = max(0, k - cur_jp_idx)
                        dist_bwd = max(0, cur_jp_idx - k)
                        anchored = False
                        if dist_bwd > 0 or dist_fwd > 5:
                            if 0.52 <= raw_sc < 0.68 and dist_fwd > 5 and _has_lookahead_anchor(k + L):
                                anchored = True
                                req_raw = 0.52
                            else:
                                req_raw = 0.68
                        elif dist_fwd >= 3:
                            req_raw = 0.58
                        else:
                            req_raw = 0.45
                        if raw_sc < req_raw:
                            continue
                        if k > cur_jp_idx and raw_sc < 0.68:
                            blocked_by_upcoming = False
                            for nb_step in range(1, min(4, n_b - i)):
                                nb_jp = all_bubbles[i + nb_step].get('jp_text', '')
                                if not nb_jp:
                                    continue
                                if full_span_similarity(nb_jp, span_txt) >= max(0.65, raw_sc + 0.14):
                                    blocked_by_upcoming = True
                                    break
                                cands = [nb_jp]
                                if i + nb_step + 1 < n_b:
                                    nb2_jp = all_bubbles[i + nb_step + 1].get('jp_text', '')
                                    if nb2_jp:
                                        cands.append(nb_jp + nb2_jp)
                                for sk in range(cur_jp_idx, k):
                                    if not _span_edges_spoken(sk, 1) or _span_has_used(sk, 1):
                                        continue
                                    sk_txt = jp_subs[sk]['text']
                                    for cb in cands:
                                        if full_span_similarity(cb, sk_txt) >= max(0.62, raw_sc + 0.08) or jp_similarity(cb, sk_txt) >= max(0.64, raw_sc + 0.08):
                                            blocked_by_upcoming = True
                                            break
                                    if blocked_by_upcoming:
                                        break
                                if blocked_by_upcoming:
                                    break
                            if blocked_by_upcoming:
                                continue
                        sp_cnt = _spoken_sub_count(k, L)
                        d_pen = _dist_penalty(k) * (0.5 if anchored else 1.0)
                        sc = raw_sc - 0.022 * max(0, sp_cnt - 1) - d_pen
                        if sc > best_sc:
                            best_sc = sc
                            best_span = (k, L)
            if best_sc < 0.55 and len(b_clean) >= 8:
                for k in range(max(0, cur_jp_idx - 12), min(len(jp_subs), cur_jp_idx + 35)):
                    for L in range(1, 5):
                        if k + L <= len(jp_subs) and _span_edges_spoken(k, L) and not _span_has_used(k, L):
                            if L > 1 and not _merged_span_edges_valid(b_jp, k, L, i):
                                continue
                            span_txt = ' '.join(s['text'] for s in jp_subs[k:k+L])
                            sp_cnt = _spoken_sub_count(k, L)
                            sc = full_span_similarity(b_jp, span_txt) - 0.022 * max(0, sp_cnt - 1)
                            if sc > best_sc and (sc >= 0.72 or (sc >= 0.60 and _has_lookahead_anchor(k + L))):
                                best_sc = sc
                                best_span = (k, L)
            min_thresh = 0.45

        if best_span is None or best_sc < min_thresh:
            results.append({
                'page': b['page'],
                'file_path': b.get('file_path', ''),
                'bubble_idx': b['bubble_idx'],
                'bbox': b.get('bbox'),
                'box_rect': b.get('box_rect'),
                'poly_pts': b.get('poly_pts'),
                'is_inverted': b.get('is_inverted', False),
                'needs_bleach': b.get('needs_bleach', True),
                'needs_inpaint': bool(b.get('needs_inpaint', False)),
                'is_free_text': bool(b.get('is_free_text', False)),
                'is_screentone': bool(b.get('is_screentone', False)),
                'bubble_shape': b.get('bubble_shape', 'oval'),
                'manga_jp': b_jp,
                'anime_jp': '—',
                'anime_ar': '',
                'score': round(best_sc * 100.0, 1) if best_sc > 0 else 0.0,
                'status': 'MANGA_ONLY',
                'ar_nums': [],
                'jp_nums': []
            })
            i += 1
            continue

        bk, bL = _trim_span_edge_noise(jp_subs, *best_span)
        span_subs = jp_subs[bk:bk+bL]
        start_ms, end_ms = span_subs[0]['start'], span_subs[-1]['end']
        ar_matched = find_overlapping_ar_subs(ar_subs, start_ms, end_ms)
        ar_combined = ' '.join(a['text'].replace('\n', ' ') for a in ar_matched)
        jp_raw_combined = ' '.join(strip_cc_annotations(s['text']).replace('\n', ' ').strip() for s in span_subs)
        sc_pct = round(min(100.0, jp_similarity(b_jp, jp_raw_combined) * 100.0), 1)

        results.append({
            'page': b['page'],
            'file_path': b.get('file_path', ''),
            'bubble_idx': b['bubble_idx'],
            'bbox': b.get('bbox'),
            'box_rect': b.get('box_rect'),
            'poly_pts': b.get('poly_pts'),
            'is_inverted': b.get('is_inverted', False),
            'needs_bleach': b.get('needs_bleach', True),
            'needs_inpaint': bool(b.get('needs_inpaint', False)),
            'is_free_text': bool(b.get('is_free_text', False)),
            'is_screentone': bool(b.get('is_screentone', False)),
            'bubble_shape': b.get('bubble_shape', 'oval'),
            'manga_jp': b_jp,
            'anime_jp': jp_raw_combined,
            'anime_ar': inject_manga_expressions(ar_combined, b_jp),
            'score': sc_pct,
            'status': 'MERGED' if bL > 1 else 'MATCHED',
            'ar_nums': [a['num'] for a in ar_matched],
            'jp_nums': [s['idx'] for s in span_subs]
        })
        used_jp_indices.update(range(bk, bk + bL))
        cur_jp_idx = max(cur_jp_idx, bk + bL)
        i += 1

    # 3. مرحلة ما بعد المعالجة: منع تكرار نفس السطر العربي وتقسيمه تناسبيًا على الفقاعات المتتالية المشتركة فيه
    ar_by_num = {a['num']: a['text'] for a in ar_subs}
    matched_indices = [idx for idx, r in enumerate(results) if r['ar_nums']]
    g_start = 0
    while g_start < len(matched_indices):
        group = [matched_indices[g_start]]
        union_ar = list(results[matched_indices[g_start]]['ar_nums'])
        union_jp = list(results[matched_indices[g_start]]['jp_nums'])
        g_end = g_start + 1
        while g_end < len(matched_indices):
            nxt_idx = matched_indices[g_end]
            if nxt_idx - group[-1] <= 2 and set(results[nxt_idx]['ar_nums']) & set(union_ar):
                group.append(nxt_idx)
                for anum in results[nxt_idx]['ar_nums']:
                    if anum not in union_ar:
                        union_ar.append(anum)
                for jnum in results[nxt_idx]['jp_nums']:
                    if jnum not in union_jp:
                        union_jp.append(jnum)
                g_end += 1
            else:
                break
        if len(group) >= 3 or (len(group) == 2 and results[group[0]]['anime_ar'] == results[group[1]]['anime_ar']):
            full_ar = '\n'.join(ar_by_num[anum] for anum in union_ar if anum in ar_by_num)
            has_shared_jp = len(union_jp) < sum(len(results[idx]['jp_nums']) for idx in group)
            jp_monotonic = all(
                min(results[group[t]]['jp_nums']) <= min(results[group[t + 1]]['jp_nums'])
                for t in range(len(group) - 1)
                if results[group[t]]['jp_nums'] and results[group[t + 1]]['jp_nums']
            )
            ar_order = group if jp_monotonic else sorted(
                group,
                key=lambda idx: (min(results[idx]['jp_nums']) if results[idx]['jp_nums'] else 10**9, idx),
            )
            weights = [max(1, len(normalize_jp_for_match(results[idx]['manga_jp']))) for idx in ar_order]
            ar_parts = split_arabic_proportionally(full_ar, weights)
            for k_idx, r_idx in enumerate(ar_order):
                results[r_idx]['anime_ar'] = inject_manga_expressions(
                    ar_parts[k_idx] if k_idx < len(ar_parts) else '',
                    results[r_idx]['manga_jp']
                )
            if has_shared_jp and jp_monotonic:
                full_jp = ' '.join(strip_cc_annotations(jp_subs[j]['text']).replace('\n', ' ').strip() for j in sorted(union_jp))
                jp_parts = split_jp_by_bubbles(full_jp, [results[idx]['manga_jp'] for idx in group])
                if len(jp_parts) == len(group) and all(normalize_jp_for_match(p) for p in jp_parts):
                    old_sim_sum = sum(jp_similarity(results[idx]['manga_jp'], results[idx]['anime_jp']) for idx in group)
                    new_sim_sum = sum(jp_similarity(results[idx]['manga_jp'], jp_parts[k_idx]) for k_idx, idx in enumerate(group))
                    if new_sim_sum >= old_sim_sum - 0.05:
                        for k_idx, r_idx in enumerate(group):
                            results[r_idx]['anime_jp'] = jp_parts[k_idx]
        g_start = g_end

    # 3.5. تصحيح الكلمات المشتركة على حدود الفقاعات المتتالية (مثل انتقال "うん" بين سطرين متجاورين في CC الأنمي)
    for idx in range(len(results) - 1):
        r_cur = results[idx]
        r_nxt = results[idx + 1]
        if r_cur.get('status') == 'MANGA_ONLY' or r_nxt.get('status') == 'MANGA_ONLY':
            continue
        j1 = r_cur.get('jp_nums') or []
        j2 = r_nxt.get('jp_nums') or []
        if not j1 or not j2:
            continue
        # لا تعد توزيع النص الياباني إلا إذا كان السطران متلاصقَين زمنيًّا أو مشتركَين في نفس السطر
        if not (max(j1) == min(j2) or max(j1) + 1 == min(j2)):
            continue
        combined_ajp = (r_cur.get('anime_jp', '') + ' ' + r_nxt.get('anime_jp', '')).strip()
        cur_sim = jp_similarity(r_cur['manga_jp'], r_cur['anime_jp']) + jp_similarity(r_nxt['manga_jp'], r_nxt['anime_jp'])
        re_split = split_jp_by_bubbles(combined_ajp, [r_cur['manga_jp'], r_nxt['manga_jp']])
        if len(re_split) == 2 and re_split[0] and re_split[1]:
            same_ar = bool(r_cur.get('ar_nums')) and (r_cur.get('ar_nums') == r_nxt.get('ar_nums'))
            moved_kana = abs(len(normalize_jp_kana(re_split[0])) - len(normalize_jp_kana(r_cur.get('anime_jp', ''))))
            if not same_ar and moved_kana > 5:
                continue
            new_sim = jp_similarity(r_cur['manga_jp'], re_split[0]) + jp_similarity(r_nxt['manga_jp'], re_split[1])
            if new_sim > cur_sim + 0.04:
                r_cur['anime_jp'] = re_split[0]
                r_nxt['anime_jp'] = re_split[1]
                r_cur['score'] = round(min(100.0, jp_similarity(r_cur['manga_jp'], re_split[0]) * 100.0), 1)
                r_nxt['score'] = round(min(100.0, jp_similarity(r_nxt['manga_jp'], re_split[1]) * 100.0), 1)

    # 3.6. إنقاذ الفقاعات MANGA_ONLY (فقاعة أو عدة فقاعات متتالية) المجاورة لفقاعة ابتلعت سطرًا مركبًا في الأنمي
    def _try_rescue_group(anchor_idx, group_indices):
        r_anchor = results[anchor_idx]
        anchor_ajp = r_anchor.get('anime_jp', '')
        if not anchor_ajp or anchor_ajp == '—':
            return False
        m_jps = [results[g]['manga_jp'] for g in group_indices]
        re_split = split_jp_by_bubbles(anchor_ajp, m_jps)
        if len(re_split) != len(group_indices) or not all(p and p.strip() for p in re_split):
            return False
        sims = [jp_similarity(m_jps[k], re_split[k]) for k in range(len(group_indices))]
        if not all(_split_part_ok(m_jps[k], re_split[k], base_min=0.50) for k in range(len(group_indices))):
            return False
        old_full = full_span_similarity(r_anchor['manga_jp'], anchor_ajp)
        new_full = full_span_similarity(''.join(m_jps), anchor_ajp)
        anchor_pos = group_indices.index(anchor_idx)
        old_anchor_sim = jp_similarity(r_anchor['manga_jp'], anchor_ajp)
        if new_full <= old_full + 0.02 and sims[anchor_pos] <= old_anchor_sim + 0.01:
            return False

        anchor_ar_nums = list(r_anchor.get('ar_nums') or [])
        anchor_jp_nums = list(r_anchor.get('jp_nums') or [])
        group_set = set(group_indices)
        shared_outside = bool(anchor_ar_nums) and any(
            bool(set(results[o_idx].get('ar_nums') or []) & set(anchor_ar_nums))
            for o_idx in range(len(results)) if o_idx not in group_set
        )
        if anchor_ar_nums and not shared_outside and all(an in ar_by_num for an in anchor_ar_nums):
            full_ar = '\n'.join(ar_by_num[an] for an in anchor_ar_nums)
        else:
            full_ar = r_anchor.get('anime_ar', '')
        weights = [max(1, len(normalize_jp_for_match(results[g]['manga_jp']))) for g in group_indices]
        ar_parts = split_arabic_proportionally(full_ar, weights)
        for k_idx, g_idx in enumerate(group_indices):
            results[g_idx]['anime_jp'] = re_split[k_idx]
            results[g_idx]['anime_ar'] = inject_manga_expressions(
                ar_parts[k_idx] if k_idx < len(ar_parts) else '',
                results[g_idx]['manga_jp']
            )
            results[g_idx]['score'] = round(min(100.0, sims[k_idx] * 100.0), 1)
            results[g_idx]['status'] = 'SPLIT_1' if k_idx == 0 else 'SPLIT_2'
            results[g_idx]['ar_nums'] = list(anchor_ar_nums)
            results[g_idx]['jp_nums'] = list(anchor_jp_nums)
        return True

    for idx in range(len(results)):
        r_anchor = results[idx]
        if r_anchor.get('status') not in ('MATCHED', 'MERGED', 'SPLIT_1', 'SPLIT_2'):
            continue
        if not (r_anchor.get('anime_jp') and r_anchor.get('anime_jp') != '—'):
            continue

        # 3.6.a: إنقاذ 1..3 فقاعات MANGA_ONLY متتالية قبل الفقاعة التي ابتلعت النص
        max_pre = 0
        while max_pre < 3 and (idx - max_pre - 1) >= 0 and results[idx - max_pre - 1].get('status') == 'MANGA_ONLY':
            max_pre += 1
        for run_len in range(max_pre, 0, -1):
            if _try_rescue_group(idx, list(range(idx - run_len, idx + 1))):
                break

        # 3.6.b: إنقاذ 1..2 فقاعات MANGA_ONLY متتالية بعد الفقاعة التي ابتلعت النص
        max_post = 0
        while max_post < 2 and (idx + max_post + 1) < len(results) and results[idx + max_post + 1].get('status') == 'MANGA_ONLY':
            max_post += 1
        for run_len in range(max_post, 0, -1):
            if _try_rescue_group(idx, list(range(idx, idx + run_len + 1))):
                break

    # 3.7. إنقاذ محلي للفقاعات MANGA_ONLY ضمن النافذة المحصورة بين أقرب فقاعتين متطابقتين قبلها وبعدها
    used_jp_local = {j for r_u in results for j in (r_u.get('jp_nums') or [])}
    for idx_r, r_m in enumerate(results):
        if r_m.get('status') != 'MANGA_ONLY' or r_m.get('is_free_text'):
            continue
        m_jp_loc = (r_m.get('manga_jp') or '').strip()
        if not m_jp_loc or re.search(r'\(\d{1,2}\)', m_jp_loc):
            continue
        b_kana_loc = normalize_jp_kana(m_jp_loc)
        if len(b_kana_loc) < 2:
            continue
        lo_jp = None
        for p_i in range(idx_r - 1, -1, -1):
            p_jns = results[p_i].get('jp_nums') or []
            if p_jns:
                lo_jp = max(p_jns)
                break
        hi_jp = None
        for n_i in range(idx_r + 1, len(results)):
            n_jns = results[n_i].get('jp_nums') or []
            if n_jns:
                hi_jp = min(n_jns)
                break
        if lo_jp is None and hi_jp is None:
            continue
        w_start = max(0, (lo_jp - 8) if lo_jp is not None else max(0, hi_jp - 18))
        w_end = min(len(jp_subs), (hi_jp + 8) if hi_jp is not None else (lo_jp + 18))
        if w_start >= w_end:
            continue
        loc_thresh = 0.80 if len(b_kana_loc) <= 4 else (0.64 if len(b_kana_loc) <= 8 else 0.56)
        best_l_sc = 0.0
        best_l_span = None
        for k_l in range(w_start, w_end):
            for L_l in (1, 2, 3):
                if k_l + L_l <= len(jp_subs) and _span_edges_spoken(k_l, L_l):
                    if any((k_l + o_l) in used_jp_local for o_l in range(L_l)):
                        continue
                    sp_txt_l = ' '.join(s['text'] for s in jp_subs[k_l:k_l + L_l])
                    sc_l = max(full_span_similarity(m_jp_loc, sp_txt_l), jp_similarity(m_jp_loc, sp_txt_l) * 0.94)
                    sp_cnt_l = _spoken_sub_count(k_l, L_l)
                    sc_adj = sc_l - 0.02 * max(0, sp_cnt_l - 1)
                    if sc_adj > best_l_sc:
                        best_l_sc = sc_adj
                        best_l_span = (k_l, L_l)
        if best_l_span is not None and best_l_sc >= loc_thresh:
            bk_l, bL_l = _trim_span_edge_noise(jp_subs, *best_l_span)
            sp_subs_l = jp_subs[bk_l:bk_l + bL_l]
            ar_m_l = find_overlapping_ar_subs(ar_subs, sp_subs_l[0]['start'], sp_subs_l[-1]['end'])
            ar_c_l = ' '.join(a['text'].replace('\n', ' ') for a in ar_m_l)
            jp_c_l = ' '.join(strip_cc_annotations(s['text']).replace('\n', ' ').strip() for s in sp_subs_l)
            r_m['anime_jp'] = jp_c_l
            r_m['anime_ar'] = inject_manga_expressions(ar_c_l, m_jp_loc)
            r_m['jp_nums'] = [s['idx'] for s in sp_subs_l]
            r_m['ar_nums'] = [a['num'] for a in ar_m_l]
            r_m['score'] = round(min(100.0, jp_similarity(m_jp_loc, jp_c_l) * 100.0), 1)
            r_m['status'] = 'MERGED' if bL_l > 1 else 'MATCHED'
            used_jp_local.update(range(bk_l, bk_l + bL_l))

    # 3.75. مطابقة بطاقات تعريف الشخصيات المستخرجة من طبقة المحاكاة في ملف ASS
    ar_cards = [a for a in ar_subs if a.get('is_namecard') and a.get('card_age') is not None]
    if ar_cards:
        used_card_nums = set()
        for idx_r, r_m in enumerate(results):
            if r_m.get('status') != 'MANGA_ONLY':
                continue
            m_jp = (r_m.get('manga_jp') or '').strip()
            m_age = _extract_manga_card_age(m_jp)
            if m_age is None:
                continue
            lo_t = None
            for p_i in range(idx_r - 1, -1, -1):
                if results[p_i].get('status') == 'ANIME_ONLY':
                    continue
                p_jns = results[p_i].get('jp_nums') or []
                if p_jns:
                    lo_t = int(jp_subs[max(p_jns)]['start'])
                    break
            hi_t = None
            for n_i in range(idx_r + 1, len(results)):
                if results[n_i].get('status') == 'ANIME_ONLY':
                    continue
                n_jns = results[n_i].get('jp_nums') or []
                if n_jns:
                    hi_t = int(jp_subs[min(n_jns)]['end'])
                    break
            best_card = None
            best_c_score = -1e9
            for card in ar_cards:
                if card['num'] in used_card_nums or card['card_age'] != m_age:
                    continue
                cs = int(card['start'])
                ce = int(card['end'])
                if lo_t is not None and hi_t is not None:
                    win_lo, win_hi = min(lo_t, hi_t), max(lo_t, hi_t)
                    if ce >= win_lo and cs <= win_hi:
                        dt_ms = 0
                    else:
                        dt_ms = min(abs(cs - win_hi), abs(ce - win_lo))
                elif lo_t is not None or hi_t is not None:
                    t_anc = lo_t if lo_t is not None else hi_t
                    dt_ms = 0 if cs <= t_anc <= ce else min(abs(cs - t_anc), abs(ce - t_anc))
                else:
                    dt_ms = 0
                if dt_ms > 90_000:
                    continue
                tie = _card_name_tiebreak(m_jp, card['text'])
                x_tie = 0.0001 * float(card.get('card_x') or 0.0)
                cand_score = tie - (dt_ms / 2500.0) + x_tie
                if cand_score > best_c_score:
                    best_c_score = cand_score
                    best_card = card
            if best_card is not None:
                r_m['anime_jp'] = '— (بطاقة تعريف من المحاكاة)'
                r_m['anime_ar'] = best_card['text']
                r_m['score'] = 100.0
                r_m['status'] = 'MATCHED'
                r_m['is_namecard_match'] = True
                r_m['ar_nums'] = [best_card['num']]
                used_card_nums.add(best_card['num'])

    # 3.8. إدراج سطور الحلقة الواقعة في الفجوات بين فقاعتين متطابقتين (مثل نصوص السكرينتون دون حدود فقاعة)
    used_jp_nums = set()
    used_ar_nums = set()
    for r in results:
        for j in (r.get('jp_nums') or []):
            used_jp_nums.add(j)
        for a_n in (r.get('ar_nums') or []):
            used_ar_nums.add(a_n)

    def _build_anime_only_recs(gap_js, target_page, target_fp):
        pending_groups = []
        gap_ar_nums = set()
        for j in gap_js:
            s = jp_subs[j]
            jp_clean = strip_cc_annotations(s['text']).replace('\n', ' ').strip()
            jp_norm = normalize_jp_for_match(jp_clean)
            if not jp_clean or not jp_norm:
                continue
            ar_matched = find_overlapping_ar_subs(ar_subs, s['start'], s['end'])
            fresh_ar = [a for a in ar_matched if a['num'] not in used_ar_nums]
            ar_key = tuple(a['num'] for a in fresh_ar)

            if pending_groups and ar_key and pending_groups[-1]['ar_key'] == ar_key:
                pending_groups[-1]['jp'].append(s)
            else:
                unseen_ar = [a for a in fresh_ar if a['num'] not in gap_ar_nums]
                pending_groups.append({'jp': [s], 'ar': unseen_ar, 'ar_key': ar_key if unseen_ar else ()})
                for a in unseen_ar:
                    gap_ar_nums.add(a['num'])
        used_ar_nums.update(gap_ar_nums)
        used_jp_nums.update(gap_js)

        gap_recs = []
        for grp in pending_groups:
            grp_jp = grp['jp']
            grp_ar = grp['ar']
            jp_combined = ' '.join(
                strip_cc_annotations(s['text']).replace('\n', ' ').strip() for s in grp_jp
            ).strip()
            ar_combined = ' '.join(a['text'].replace('\n', ' ').strip() for a in grp_ar).strip()
            if not ar_combined and len(normalize_jp_for_match(jp_combined)) < 2:
                continue
            gap_recs.append({
                'page': target_page,
                'file_path': target_fp,
                'bubble_idx': 'حلقة',
                'bbox': None,
                'box_rect': None,
                'poly_pts': None,
                'is_inverted': False,
                'needs_bleach': False,
                'bubble_shape': 'anime_only',
                'manga_jp': '',
                'anime_jp': jp_combined,
                'anime_ar': ar_combined,
                'score': 0.0,
                'status': 'ANIME_ONLY',
                'ar_nums': [a['num'] for a in grp_ar],
                'jp_nums': [s['idx'] for s in grp_jp],
            })
        return gap_recs

    all_pages = []
    if isinstance(page_meta, dict):
        for fp_m, meta in page_meta.items():
            if isinstance(meta, dict) and meta.get('p_num') not in (None, ''):
                try:
                    all_pages.append((int(meta['p_num']), fp_m))
                except (ValueError, TypeError):
                    pass
        all_pages.sort(key=lambda x: x[0])

    anchor_positions = [idx for idx, r in enumerate(results) if r.get('jp_nums')]
    leading_recs = []
    trailing_recs = []
    if anchor_positions:
        first_anchor = results[anchor_positions[0]]
        first_min_j = min(first_anchor['jp_nums'])
        lead_js = [
            j for j in range(0, first_min_j)
            if 0 <= j < len(jp_subs) and j not in used_jp_nums
        ]
        if 1 <= len(lead_js) <= 10:
            lead_page = first_anchor['page']
            lead_fp = first_anchor.get('file_path', '')
            try:
                first_p_int = int(first_anchor['page'])
                prev_pages = [(pn, pfp) for pn, pfp in all_pages if pn < first_p_int]
                if prev_pages:
                    lead_page, lead_fp = prev_pages[-1]
            except (ValueError, TypeError):
                pass
            leading_recs = _build_anime_only_recs(lead_js, lead_page, lead_fp)

    insertions_after = {}
    for pos_a, pos_b in zip(anchor_positions, anchor_positions[1:]):
        prev_max_j = max(results[pos_a]['jp_nums'])
        next_min_j = min(results[pos_b]['jp_nums'])
        if next_min_j <= prev_max_j + 1:
            continue
        gap_js = [
            j for j in range(prev_max_j + 1, next_min_j)
            if 0 <= j < len(jp_subs) and j not in used_jp_nums
        ]
        if not gap_js or len(gap_js) > 15:
            continue
        anchor_a = results[pos_a]
        gap_recs = _build_anime_only_recs(gap_js, anchor_a['page'], anchor_a.get('file_path', ''))
        if gap_recs:
            insertions_after[pos_a] = gap_recs

    if anchor_positions:
        last_anchor = results[anchor_positions[-1]]
        last_max_j = max(last_anchor['jp_nums'])
        trail_js = [
            j for j in range(last_max_j + 1, len(jp_subs))
            if 0 <= j < len(jp_subs) and j not in used_jp_nums
        ]
        if 1 <= len(trail_js) <= 10:
            trailing_recs = _build_anime_only_recs(trail_js, last_anchor['page'], last_anchor.get('file_path', ''))

    if leading_recs or insertions_after or trailing_recs:
        merged_results = list(leading_recs)
        for idx, r in enumerate(results):
            merged_results.append(r)
            if idx in insertions_after:
                merged_results.extend(insertions_after[idx])
        merged_results.extend(trailing_recs)
        results = merged_results

    # 4. توليد HTML الفوارق الحمراء لكل صف
    for r in results:
        m_jp_raw = (r.get('manga_jp') or '').replace('\n', ' ').strip()
        if r.get('status') == 'MANGA_ONLY':
            m_mask = [True] * len(m_jp_raw)
            r['manga_jp_html'] = format_diff_rich_html(m_jp_raw, m_mask)
            r['anime_jp_html'] = '<span style="color:#78909c;">—</span>'
            r['has_diff'] = True
        elif r.get('status') == 'ANIME_ONLY':
            a_jp_raw = strip_cc_annotations(r.get('anime_jp') or '').replace('\n', ' ').strip()
            r['anime_jp'] = a_jp_raw or '—'
            r['manga_jp'] = ''
            r['manga_jp_html'] = '<span style="color:#78909c;">—</span>'
            r['anime_jp_html'] = format_diff_rich_html(a_jp_raw, [False] * len(a_jp_raw)) if a_jp_raw else '<span style="color:#78909c;">—</span>'
            r['has_diff'] = False
        elif r.get('is_namecard_match'):
            r['manga_jp_html'] = format_diff_rich_html(m_jp_raw, [False] * len(m_jp_raw)) if m_jp_raw else '<span style="color:#78909c;">—</span>'
            r['anime_jp'] = 'بطاقة تعريف (محاكاة)'
            r['anime_jp_html'] = '<span style="color:#80cbc4;">بطاقة تعريف (محاكاة)</span>'
            r['has_diff'] = False
        else:
            a_jp_raw = strip_cc_annotations(r.get('anime_jp') or '').replace('\n', ' ').strip()
            r['anime_jp'] = a_jp_raw or '—'
            m_mask, a_mask = get_diff_masks(m_jp_raw, a_jp_raw)
            r['manga_jp_html'] = format_diff_rich_html(m_jp_raw, m_mask)
            r['anime_jp_html'] = format_diff_rich_html(a_jp_raw, a_mask) if a_jp_raw else '<span style="color:#78909c;">—</span>'
            r['has_diff'] = has_real_diff(m_mask) or has_real_diff(a_mask)

    return results


def _clip_poly_pts_to_bbox(poly_pts, bbox, pad_left=0, pad_right=0):
    """قص مضلع الفقاعة داخل حدود مربع فص محدد لإنتاج مضلع مغلق مستقل لكل فص بعد التقسيم."""
    import math
    if not poly_pts or len(poly_pts) < 3 or not bbox or len(bbox) != 4:
        return None, None
    bx, by, bw, bh = [float(v) for v in bbox]
    if bw < 4.0 or bh < 4.0:
        return None, None
    try:
        x1 = int(math.floor(bx)) - int(pad_left)
        y1 = int(math.floor(by))
        x2 = int(math.ceil(bx + bw)) + int(pad_right)
        y2 = int(math.ceil(by + bh))
        w_clip = max(1, x2 - x1)
        h_clip = max(1, y2 - y1)
        ox = x1 - 2
        oy = y1 - 2
        mask = np.zeros((h_clip + 4, w_clip + 4), dtype=np.uint8)
        pts_local = np.round(
            np.asarray(poly_pts, dtype=np.float32).reshape(-1, 2) - np.array([[ox, oy]], dtype=np.float32)
        ).astype(np.int32)
        if len(pts_local) < 3:
            return None, None
        cv2.fillPoly(mask, [pts_local], 255)
        clipped = np.zeros_like(mask)
        clipped[2:2 + h_clip, 2:2 + w_clip] = mask[2:2 + h_clip, 2:2 + w_clip]
        cnts, _ = cv2.findContours(clipped, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts:
            return None, None
        best_cnt = max(cnts, key=cv2.contourArea)
        if cv2.contourArea(best_cnt) < 80 or len(best_cnt) < 4:
            return None, None
        rx, ry, rw, rh = cv2.boundingRect(best_cnt)
        clipped_poly = [[float(p[0][0] + ox), float(p[0][1] + oy)] for p in best_cnt]
        tight_bbox = [int(rx + ox), int(ry + oy), int(rw), int(rh)]
        return clipped_poly, tight_bbox
    except Exception:
        return None, None


def detect_compound_bubble_split(img, bx, by, bw, bh, bubble_shape='oval', solid_mask=None):
    """
    كشف وتحديد نقطة فصل الفقاعة المركبة العريضة (فص أيمن + فص أيسر)
    بناءً على الثلمة الذيلية الصاعدة من الحافة السفلية، مع التثبيت التام
    في منتصف الفجوة البيضاء العمودية الخالية من الحبر كي لا يُقطع أي حرف أبدًا.
    """
    if bubble_shape == 'box':
        return None
    bx_i, by_i, bw_i, bh_i = int(bx), int(by), int(bw), int(bh)
    if bw_i < 1.20 * bh_i or bw_i < 140 or bh_i < 80:
        return None

    h_img, w_img = img.shape[:2]
    y1, y2 = max(0, by_i), min(h_img, by_i + bh_i)
    x1, x2 = max(0, bx_i), min(w_img, bx_i + bw_i)
    roi = img[y1:y2, x1:x2]
    if roi.size == 0:
        return None

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) if len(roi.shape) == 3 else roi
    _, thresh = cv2.threshold(gray, 220, 255, cv2.THRESH_BINARY)
    min_x_range = int(bw_i * 0.30)
    max_x_range = int(bw_i * 0.70)
    bottom_notches = []
    for x in range(min_x_range, max_x_range):
        ys = np.where(thresh[:, x] == 255)[0]
        if len(ys) > 0:
            bot_y = ys[-1]
            notch_depth = bh_i - bot_y
            bottom_notches.append((notch_depth, x))

    if not bottom_notches:
        return None

    bottom_notches.sort(reverse=True)
    best_depth, best_x = bottom_notches[0]
    if best_depth < 0.20 * bh_i:
        return None

    # التثبيت داخل الفجوة البيضاء العمودية الخالية من الحبر قرب موقع الثلمة
    if solid_mask is not None and solid_mask[y1:y2, x1:x2].shape == gray.shape:
        inner_mask = cv2.erode(
            (solid_mask[y1:y2, x1:x2] > 0).astype(np.uint8) * 255,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
            iterations=1,
        )
    else:
        inner_mask = np.zeros_like(gray)
        if gray.shape[0] > 8 and gray.shape[1] > 8:
            inner_mask[4:-4, 4:-4] = 255
        else:
            inner_mask[:] = 255

    col_ink = ((gray < 200) & (inner_mask > 0)).sum(axis=0)
    lo = max(45, int(best_x) - 35)
    hi = min(int(bw_i) - 45, int(best_x) + 35)
    if lo >= hi:
        return None

    gutter_x = None
    for ink_tol in (0, 2):
        cand_xs = [x for x in range(lo, hi) if col_ink[x] <= ink_tol]
        if not cand_xs:
            continue
        runs = []
        cur = [cand_xs[0]]
        for cx_g in cand_xs[1:]:
            if cx_g == cur[-1] + 1:
                cur.append(cx_g)
            else:
                runs.append(cur)
                cur = [cx_g]
        runs.append(cur)
        runs.sort(
            key=lambda r: (
                1 if len(r) >= 4 else 0,
                -abs((r[0] + r[-1]) * 0.5 - best_x) + len(r) * 0.8,
            ),
            reverse=True,
        )
        gutter_x = int(round((runs[0][0] + runs[0][-1]) * 0.5))
        break

    if gutter_x is None or col_ink[gutter_x] > 2:
        return None

    left_w = gutter_x
    right_w = bw_i - gutter_x
    if left_w < 45 or right_w < 45:
        return None
    if int(col_ink[:gutter_x].sum()) < 60 or int(col_ink[gutter_x:].sum()) < 60:
        return None

    return int(gutter_x)


def extract_chapter_bubbles_with_cache(
    images_list,
    detect_bubbles_fn,
    analyze_interior_fn,
    classify_shape_fn,
    progress_cb=None,
    is_cancelled_fn=None,
    force_reocr=False,
    detect_printed_free_texts_fn=None,
    ocr_lang="auto",
):
    """
    استخراج فقاعات الفصل وترتيبها وفق الإطارات وقراءة النص الأصلي (ياباني / إنجليزي / تلقائي) مع حفظ واسترجاع الكاش تلقائيًا.
    يعيد: (chapter_data, page_meta)
    """
    ocr_lang = str(ocr_lang or "auto").strip().lower()
    if ocr_lang not in ("auto", "jp", "en"):
        ocr_lang = "auto"
    if not images_list:
        return {}, {}

    first_dir = os.path.dirname(os.path.abspath(images_list[0]))
    cache_path = os.path.join(first_dir, ".cleanmanga_ocr_cache.json")
    raw_cache = {}
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                raw_cache = json.load(f) or {}
        except Exception:
            raw_cache = {}

    legacy_cache = {}
    chapter_data = {}
    page_meta = {}
    ocr_engine = None
    cache_dirty = False
    total = len(images_list)

    for idx, file_path in enumerate(images_list):
        if is_cancelled_fn and is_cancelled_fn():
            break

        fname = os.path.basename(file_path)
        stem_nums = re.findall(r'\d+', os.path.splitext(fname)[0])
        p_num = int(stem_nums[-1]) if stem_nums else (idx + 1)
        p_key = str(p_num)

        cached_page = raw_cache.get(fname) or raw_cache.get(p_key)
        if (
            not force_reocr
            and isinstance(cached_page, dict)
            and "bubbles" in cached_page
            and "punct_records" in cached_page
            and cached_page.get("en_ocr_v", 0) >= 6
            and cached_page.get("ocr_lang", "auto") == ocr_lang
            and all("box_rect" in b and "jp_text" in b for b in cached_page["bubbles"])
            and not (
                any(b.get("is_compound_lobe") for b in cached_page["bubbles"])
                and cached_page.get("compound_split_v", 0) < 2
            )
        ):
            bubbles_list = []
            for b in cached_page["bubbles"]:
                b_copy = dict(b)
                b_copy["file_path"] = file_path
                b_copy["page"] = p_num
                bubbles_list.append(b_copy)

            # ترقية سريعة للكاش القديم لإضافة النصوص المطبوعة الحرة (دون إعادة قراءة الفقاعات العادية)
            if detect_printed_free_texts_fn is not None and not cached_page.get("printed_ft_v"):
                if progress_cb:
                    progress_cb(idx + 1, total, f"فحص النصوص الحرة المطبوعة في صفحة {fname} ({idx + 1}/{total})...")
                try:
                    with open(file_path, "rb") as f_up:
                        bytes_up = bytearray(f_up.read())
                    img_up = cv2.imdecode(np.asarray(bytes_up, dtype=np.uint8), cv2.IMREAD_COLOR)
                except Exception:
                    img_up = None
                if img_up is not None:
                    h_up, w_up = img_up.shape[:2]
                    try:
                        printed_regs = detect_printed_free_texts_fn(img_up, None) or []
                    except Exception:
                        printed_regs = []
                    added_ft = False
                    for pr in printed_regs:
                        pb = pr.get('bbox') if isinstance(pr, dict) else None
                        if not pb or len(pb) != 4:
                            continue
                        px, py, pw, ph = [int(round(float(v))) for v in pb]
                        if pw < 16 or ph < 16:
                            continue
                        pcx, pcy = px + pw / 2.0, py + ph / 2.0
                        dup = False
                        for existing in bubbles_list:
                            eb = existing.get('bbox')
                            if not eb or len(eb) != 4:
                                continue
                            ex, ey, ew, eh = [float(v) for v in eb]
                            if ex - 4 <= pcx <= ex + ew + 4 and ey - 4 <= pcy <= ey + eh + 4:
                                dup = True
                                break
                            ix1, iy1 = max(px, ex), max(py, ey)
                            ix2, iy2 = min(px + pw, ex + ew), min(py + ph, ey + eh)
                            inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
                            union = float(pw * ph) + (ew * eh) - inter
                            if union > 0 and (inter / union) > 0.25:
                                dup = True
                                break
                        if dup:
                            continue
                        if ocr_engine is None:
                            ocr_engine = MangaOCROnnx.get_instance()
                        pad = 6
                        crop = img_up[max(0, py - pad):min(h_up, py + ph + pad), max(0, px - pad):min(w_up, px + pw + pad)]
                        txt_ft = (ocr_engine(crop) or "").strip() if crop.size > 0 else ""
                        cleaned_ft = re.sub(r"[\s\u3000・….,。、!！?？ー─―~～「」『』()（）\[\]【】\"'”’“‘]+", "", txt_ft)
                        if len(cleaned_ft) < 2:
                            continue
                        bubbles_list.append({
                            'bx': px, 'by': py, 'bw': pw, 'bh': ph,
                            'bbox': [px, py, pw, ph],
                            'cx': pcx, 'cy': pcy,
                            'box_rect': [float(px), float(py), float(pw), float(ph)],
                            'is_inverted': False,
                            'needs_bleach': False,
                            'needs_inpaint': True,
                            'is_free_text': True,
                            'is_screentone': True,
                            'poly_pts': [],
                            'bubble_shape': 'box',
                            'bubble_idx': 'نص حر',
                            'jp_text': txt_ft,
                            'file_path': file_path,
                            'page': p_num,
                        })
                        added_ft = True
                    if added_ft:
                        raw_cache[fname] = {
                            "p_num": p_num,
                            "bubbles": [{k: v for k, v in b.items() if k != "file_path"} for b in bubbles_list],
                            "punct_records": cached_page.get("punct_records", []),
                            "printed_ft_v": 1,
                        }
                    else:
                        cached_page["printed_ft_v"] = 1
                        raw_cache[fname] = cached_page
                    cache_dirty = True

            chapter_data[p_key] = bubbles_list
            page_meta[file_path] = {
                "p_num": p_num,
                "punct_records": cached_page.get("punct_records", []),
            }
            continue

        if progress_cb:
            progress_cb(idx + 1, total, f"جاري قراءة فقاعات الصفحة {fname} بالذكاء الاصطناعي ({idx + 1}/{total})...")

        try:
            with open(file_path, "rb") as f:
                bytes_data = bytearray(f.read())
            img = cv2.imdecode(np.asarray(bytes_data, dtype=np.uint8), cv2.IMREAD_COLOR)
        except Exception:
            img = None

        if img is None:
            chapter_data[p_key] = []
            page_meta[file_path] = {"p_num": p_num, "punct_records": []}
            continue

        h_img, w_img = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        bubbles_from_mask, needs_bleach = detect_bubbles_fn(img, file_path)
        bubble_records = []
        punct_records = []

        for b in (bubbles_from_mask or []):
            approx, solid, (bx, by, bw, bh) = b
            bx_i, by_i = max(0, int(bx)), max(0, int(by))
            bw_i, bh_i = min(w_img - bx_i, int(bw)), min(h_img - by_i, int(bh))
            if bw_i <= 10 or bh_i <= 10:
                continue

            roi = gray[by_i:by_i+bh_i, bx_i:bx_i+bw_i]
            mask_roi = solid[by_i:by_i+bh_i, bx_i:bx_i+bw_i] if solid is not None else None
            pts = roi[mask_roi > 0] if (mask_roi is not None and mask_roi.shape[:2] == roi.shape[:2]) else roi.reshape(-1)
            is_inverted = bool(len(pts) > 0 and np.mean(pts) < 90)

            poly_pts = [[float(pt[0][0]), float(pt[0][1])] for pt in approx] if approx is not None else []
            bubble_shape = classify_shape_fn(approx=approx, solid=solid, bw=bw_i, bh=bh_i)

            ctype, _, _ = analyze_interior_fn(img, solid, bx_i, by_i, bw_i, bh_i)
            if ctype == 'dots_only':
                continue
            if ctype == 'punctuation_only':
                if needs_bleach and poly_pts:
                    punct_records.append({
                        'poly_pts': poly_pts,
                        'bbox': [bx_i, by_i, bw_i, bh_i],
                        'is_inverted': is_inverted
                    })
                continue

            split_x = detect_compound_bubble_split(img, bx_i, by_i, bw_i, bh_i, bubble_shape=bubble_shape, solid_mask=solid)
            if split_x is not None:
                # تقسيم الفقاعة المركبة إلى فصين مستقلين (أيمن وأيسر) مع قص المضلع لكل فص
                w_r = max(24, bw_i - split_x)
                bx_r = bx_i + split_x
                raw_bbox_r = [bx_r, by_i, w_r, bh_i]
                poly_r, tight_r = _clip_poly_pts_to_bbox(poly_pts, raw_bbox_r, pad_left=1, pad_right=0)
                if tight_r and tight_r[2] >= 20 and tight_r[3] >= 20:
                    bbox_r = [bx_r, int(tight_r[1]), w_r, int(tight_r[3])]
                else:
                    bbox_r = raw_bbox_r
                pad_rw = max(4.0, bbox_r[2] * 0.08)
                pad_rh = max(4.0, bbox_r[3] * 0.08)
                box_rect_r = [
                    float(bbox_r[0] + pad_rw), float(bbox_r[1] + pad_rh),
                    max(24.0, float(bbox_r[2] - 2.0 * pad_rw)), max(24.0, float(bbox_r[3] - 2.0 * pad_rh))
                ]
                bubble_records.append({
                    'bx': bbox_r[0], 'by': bbox_r[1], 'bw': bbox_r[2], 'bh': bbox_r[3],
                    'bbox': bbox_r,
                    'cx': bbox_r[0] + bbox_r[2] / 2.0, 'cy': bbox_r[1] + bbox_r[3] / 2.0,
                    'box_rect': box_rect_r,
                    'is_inverted': is_inverted,
                    'needs_bleach': bool(needs_bleach),
                    'poly_pts': poly_r,
                    'bubble_shape': bubble_shape,
                    '_solid': solid,
                    '_ocr_bbox': raw_bbox_r,
                    'is_compound_lobe': True,
                    'lobe_side': 'right'
                })

                w_l = max(24, split_x)
                bx_l = bx_i
                raw_bbox_l = [bx_l, by_i, w_l, bh_i]
                poly_l, tight_l = _clip_poly_pts_to_bbox(poly_pts, raw_bbox_l, pad_left=0, pad_right=1)
                if tight_l and tight_l[2] >= 20 and tight_l[3] >= 20:
                    bbox_l = [bx_l, int(tight_l[1]), w_l, int(tight_l[3])]
                else:
                    bbox_l = raw_bbox_l
                pad_lw = max(4.0, bbox_l[2] * 0.08)
                pad_lh = max(4.0, bbox_l[3] * 0.08)
                box_rect_l = [
                    float(bbox_l[0] + pad_lw), float(bbox_l[1] + pad_lh),
                    max(24.0, float(bbox_l[2] - 2.0 * pad_lw)), max(24.0, float(bbox_l[3] - 2.0 * pad_lh))
                ]
                bubble_records.append({
                    'bx': bbox_l[0], 'by': bbox_l[1], 'bw': bbox_l[2], 'bh': bbox_l[3],
                    'bbox': bbox_l,
                    'cx': bbox_l[0] + bbox_l[2] / 2.0, 'cy': bbox_l[1] + bbox_l[3] / 2.0,
                    'box_rect': box_rect_l,
                    'is_inverted': is_inverted,
                    'needs_bleach': bool(needs_bleach),
                    'poly_pts': poly_l,
                    'bubble_shape': bubble_shape,
                    '_solid': solid,
                    '_ocr_bbox': raw_bbox_l,
                    'is_compound_lobe': True,
                    'lobe_side': 'left'
                })
            else:
                cx = bx_i + bw_i / 2.0
                cy = by_i + bh_i / 2.0
                pad_w = max(4.0, bw_i * 0.08)
                pad_h = max(4.0, bh_i * 0.08)
                box_rect = [
                    float(bx_i + pad_w),
                    float(by_i + pad_h),
                    max(24.0, float(bw_i - 2.0 * pad_w)),
                    max(24.0, float(bh_i - 2.0 * pad_h))
                ]

                bubble_records.append({
                    'bx': bx_i, 'by': by_i, 'bw': bw_i, 'bh': bh_i,
                    'bbox': [bx_i, by_i, bw_i, bh_i],
                    'cx': cx, 'cy': cy,
                    'box_rect': box_rect,
                    'is_inverted': is_inverted,
                    'needs_bleach': bool(needs_bleach),
                    'poly_pts': poly_pts,
                    'bubble_shape': bubble_shape,
                    '_solid': solid
                })

        if detect_printed_free_texts_fn is not None:
            try:
                printed_regs = detect_printed_free_texts_fn(img, bubbles_from_mask) or []
            except Exception:
                printed_regs = []
            for pr in printed_regs:
                pb = pr.get('bbox') if isinstance(pr, dict) else None
                if not pb or len(pb) != 4:
                    continue
                px, py, pw, ph = [int(round(float(v))) for v in pb]
                if pw < 16 or ph < 16:
                    continue
                pcx, pcy = px + pw / 2.0, py + ph / 2.0
                dup = False
                for existing in bubble_records:
                    eb = existing.get('bbox')
                    if not eb or len(eb) != 4:
                        continue
                    ex, ey, ew, eh = [float(v) for v in eb]
                    if ex - 4 <= pcx <= ex + ew + 4 and ey - 4 <= pcy <= ey + eh + 4:
                        dup = True
                        break
                    ix1, iy1 = max(px, ex), max(py, ey)
                    ix2, iy2 = min(px + pw, ex + ew), min(py + ph, ey + eh)
                    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
                    union = float(pw * ph) + (ew * eh) - inter
                    if union > 0 and (inter / union) > 0.25:
                        dup = True
                        break
                if not dup:
                    bubble_records.append({
                        'bx': px, 'by': py, 'bw': pw, 'bh': ph,
                        'bbox': [px, py, pw, ph],
                        'cx': pcx, 'cy': pcy,
                        'box_rect': [float(px), float(py), float(pw), float(ph)],
                        'is_inverted': False,
                        'needs_bleach': False,
                        'needs_inpaint': True,
                        'is_free_text': True,
                        'is_screentone': True,
                        'poly_pts': [],
                        'bubble_shape': 'box',
                        '_solid': None,
                    })

        sorted_records = sort_page_bubbles_panel_aware(img, bubble_records)
        legacy_list = legacy_cache.get(p_key, []) if isinstance(legacy_cache, dict) else []

        # تجهيز قصّات الفقاعات لاكتشاف لغة الصفحة كاملةً في الوضع التلقائي
        page_crops = []
        page_legacy_texts = []
        for b_idx, b_rec in enumerate(sorted_records):
            solid_mask = b_rec.pop('_solid', None)
            ocr_bbox = b_rec.pop('_ocr_bbox', None) or b_rec['bbox']
            b_rec['bubble_idx'] = b_idx + 1
            b_rec['file_path'] = file_path
            b_rec['page'] = p_num

            matched_jp = None
            bx_i, by_i, bw_i, bh_i = b_rec['bbox']
            for leg in legacy_list:
                lb = leg.get('bbox')
                if lb and len(lb) == 4:
                    if abs(lb[0] - bx_i) <= 8 and abs(lb[1] - by_i) <= 8 and abs(lb[2] - bw_i) <= 8 and abs(lb[3] - bh_i) <= 8:
                        matched_jp = leg.get('jp_text', '')
                        break
            page_legacy_texts.append(matched_jp)
            if matched_jp is None:
                if b_rec.get('is_free_text'):
                    ih_ft, iw_ft = img.shape[:2]
                    pad_ft = 6
                    crop = img[max(0, by_i - pad_ft):min(ih_ft, by_i + bh_i + pad_ft), max(0, bx_i - pad_ft):min(iw_ft, bx_i + bw_i + pad_ft)]
                else:
                    crop = crop_bubble_interior(img, solid_mask, ocr_bbox[0], ocr_bbox[1], ocr_bbox[2], ocr_bbox[3])
                page_crops.append(crop)
            else:
                page_crops.append(None)

        effective_page_lang = ocr_lang
        prefetched_latin = {}
        uncached_indices = [i for i, lt in enumerate(page_legacy_texts) if lt is None and page_crops[i] is not None and page_crops[i].size > 0]
        if ocr_lang == "auto" and len(uncached_indices) >= 2:
            latin_ocr_pg = LatinOCROnnx.get_instance()
            _, wn_dict_pg = _get_wordninja()
            # نكتفي بفحص عيّنة من أول 4 فقاعات لتسريع الصفحات اليابانية مع دقة عالية
            probe_indices = uncached_indices[:4]
            en_hits = 0
            for ui in probe_indices:
                if is_cancelled_fn and is_cancelled_fn():
                    break
                l_txt, l_sc = latin_ocr_pg.recognize(page_crops[ui])
                prefetched_latin[ui] = (l_txt, l_sc)
                if l_txt and l_sc >= 0.72:
                    toks = re.findall(r"[A-Za-z]+", l_txt.lower())
                    has_dict_word = any(len(t) >= 2 and wn_dict_pg and t in wn_dict_pg for t in toks)
                    if has_dict_word or len([t for t in toks if len(t) >= 2]) >= 2:
                        en_hits += 1
            if en_hits >= max(2, int(len(probe_indices) * 0.5)):
                effective_page_lang = "en"
            elif en_hits == 0:
                effective_page_lang = "jp"

        final_page_bubbles = []
        for b_idx, b_rec in enumerate(sorted_records):
            if is_cancelled_fn and is_cancelled_fn():
                break
            matched_jp = page_legacy_texts[b_idx]
            if matched_jp is None:
                crop = page_crops[b_idx]
                if effective_page_lang == "en":
                    is_ft = bool(b_rec.get('is_free_text'))
                    _, _, _bw_c, _bh_c = b_rec['bbox']
                    is_tall_sfx = is_ft and (_bh_c >= max(1.0, float(_bw_c)) * 1.4)

                    if is_tall_sfx and ocr_lang == "auto":
                        # المؤثرات الرأسية في المانغا الإنجليزية تكون غالبًا باليابانية (مثل ストン...)
                        if ocr_engine is None:
                            ocr_engine = MangaOCROnnx.get_instance()
                        jp_sfx = ocr_engine(crop, ocr_lang="jp") if (crop is not None and crop.size > 0) else ""
                        matched_jp = "" if _is_degenerate_jp_ocr(jp_sfx) else jp_sfx
                    else:
                        en_vlm_pg = EnglishComicOCROnnx.get_instance()
                        if en_vlm_pg.available and crop is not None and crop.size > 0:
                            if progress_cb:
                                progress_cb(idx + 1, total, "جارٍ قراءة الفقاعات الإنجليزية بنموذج Florence-2...")
                            matched_jp = en_vlm_pg.recognize(crop)
                        if not matched_jp and b_idx in prefetched_latin:
                            l_txt, l_sc = prefetched_latin[b_idx]
                            cand_l = l_txt if (l_txt and l_sc >= 0.30) else ""
                            matched_jp = "" if _is_non_english_noise(cand_l) else cand_l
                        # إذا كان نصًّا حرًّا/مؤثرًا ولم يُنتج Florence-2 نصًّا إنجليزيًّا سليمًا، نجرّب الياباني
                        if not matched_jp and is_ft and ocr_lang == "auto" and crop is not None and crop.size > 0:
                            if ocr_engine is None:
                                ocr_engine = MangaOCROnnx.get_instance()
                            jp_sfx = ocr_engine(crop, ocr_lang="jp")
                            if not _is_degenerate_jp_ocr(jp_sfx) and _EN_JP_REAL_CHAR_RE.search(jp_sfx or ""):
                                matched_jp = jp_sfx
                else:
                    if ocr_engine is None:
                        if progress_cb:
                            progress_cb(idx + 1, total, "جارٍ تحميل نموذج قراءة الفقاعات...")
                        ocr_engine = MangaOCROnnx.get_instance()
                    if progress_cb:
                        progress_cb(idx + 1, total, f"قراءة فقاعة {b_idx + 1}/{len(sorted_records)} في صفحة {fname}...")
                    matched_jp = ocr_engine(crop, ocr_lang=effective_page_lang) if crop is not None and crop.size > 0 else ""

            b_rec['jp_text'] = matched_jp or ""
            if b_rec['jp_text'] and not normalize_jp_for_match(b_rec['jp_text']) and _JP_PURE_DOTS_RE.match(b_rec['jp_text']):
                continue
            if b_rec.get('is_free_text'):
                cleaned_ft = re.sub(r"[\s\u3000・….,。、!！?？ー─―~～「」『』()（）\[\]【】\"'”’“‘]+", "", b_rec['jp_text'])
                if len(cleaned_ft) < 2:
                    continue
                b_rec['bubble_idx'] = 'نص حر'
            final_page_bubbles.append(b_rec)

        chapter_data[p_key] = final_page_bubbles
        page_meta[file_path] = {
            "p_num": p_num,
            "punct_records": punct_records,
        }
        raw_cache[fname] = {
            "p_num": p_num,
            "bubbles": [{k: v for k, v in b.items() if k != "file_path"} for b in final_page_bubbles],
            "punct_records": punct_records,
            "printed_ft_v": 1 if detect_printed_free_texts_fn is not None else 0,
            "compound_split_v": 2,
            "en_ocr_v": 6,
            "ocr_lang": ocr_lang,
        }
        cache_dirty = True

    if cache_dirty and not (is_cancelled_fn and is_cancelled_fn()):
        try:
            tmp_cache = cache_path + ".tmp"
            with open(tmp_cache, "w", encoding="utf-8") as f:
                json.dump(raw_cache, f, ensure_ascii=False, indent=2)
            os.replace(tmp_cache, cache_path)
        except Exception as e:
            print(f"Warning: could not write OCR cache {cache_path}: {e}")

    return chapter_data, page_meta

