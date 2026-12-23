---
name: arabic-nlp-rtl
description: Handle Arabic text and right-to-left interfaces correctly. Use for Arabic normalization, search, dialects, diacritics, tokenization, OCR, Arabic writing quality, bidirectional text bugs, or RTL layout in web, documents and PDFs.
---
# Arabic NLP and RTL

## Text: normalize for matching, never for display

Keep the original string. Create a separate normalized copy for search, dedup and comparison.

```bash
echo "الْعَرَبِيَّةُ" | python scripts/normalize_ar.py --level search
```

| Level | Does | Use for |
|---|---|---|
| `clean` | NFC, removes tatweel and invisible direction marks | Storage, training text |
| `search` | Also NFKC, removes diacritics, unifies أإآٱ to ا and ى to ي, converts digits | Search, dedup |
| `loose` | Also ة to ه, ؤ to و, ئ to ي | High-recall search only |

`loose` merges different words. Never use it on training text. Never strip diacritics from Quranic text, poetry or teaching material: there, they carry meaning.

## Dialects

Identify the variety first: MSA, Gulf, Levantine, Egyptian, Iraqi or Maghrebi. Kuwaiti is Gulf but has its own vocabulary.

- Reply in the variety the user wrote in, unless the setting is formal. Formal documents use MSA.
- Do not mix dialects in one reply.
- Expect Arabizi (`7` = ح, `3` = ع, `2` = ء) and code-switching with English.
- Report evaluation results per variety. One "Arabic" score hides failures.

## Writing quality

- Write from meaning, not word by word from English. Avoid overusing "تم" with a verbal noun, and long chains of "و".
- Check number and gender agreement, especially numbers 3-10 with their noun.
- Use Arabic punctuation: ، ؛ ؟
- Choose one digit style, ٠١٢ or 012, and keep it. Follow the local convention.
- Names have several valid spellings. Ask, or keep the given one.

## RTL interfaces

```html
<html lang="ar" dir="rtl">
```
- Use logical CSS: `margin-inline-start`, `padding-inline-end`, `text-align: start`. Avoid `left` and `right`.
- Wrap user text of unknown direction in `<bdi>` or use `dir="auto"`.
- Keep code, URLs, emails and phone numbers in `dir="ltr"`.
- Mirror directional icons such as back arrows. Do not mirror logos, media controls or clocks.
- Set `letter-spacing: 0`: spacing breaks joined letters. Avoid fake italics.
- Give Arabic more line height, about 1.6-1.8, and a font with real Arabic glyphs.

**Bidi bugs:** when punctuation or numbers jump to the wrong side, isolate the embedded text. Do not reorder characters in the string.

**Images and PDFs:** disconnected or reversed letters mean the renderer lacks shaping. Use HarfBuzz-based rendering or a browser. Use reshaping libraries only as a last resort, since the text then stops being searchable.

## OCR

Work at 300 DPI or better, set the language to Arabic (plus English if mixed), and check numbers and dots (ب ت ث ن ي) by eye. Report character error rate on a small hand-checked sample.

## Test strings

Check every feature with: pure Arabic, Arabic with an English word in the middle, a phone number, a line ending in `)`, a list, and fully diacritized text.
