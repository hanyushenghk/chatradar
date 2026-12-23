"""Explicit, bounded local recognition for one manual import. No archive data is persisted."""
import hashlib
import time

import importer

LANGUAGES = frozenset("auto zh en es pt fr de ja ko ar hi ru it".split())
MAX_MEDIA = 40
MAX_WALL = 540


def audio_status():
    try:
        import speech
        return speech.status()
    except Exception:
        return dict(ready=False, provider="本机语音识别", reason="本机语音组件未就绪。")


def status():
    try:
        import image_text
        image = image_text.status()
    except Exception:
        image = dict(ready=False, provider="本机图片识别", reason="本机图片组件未就绪。")
    return {"audio": audio_status(), "image": image}


def enabled(item):
    return isinstance(item,dict) and (item.get("audio") is True or item.get("image") is True)


def run(kind, raw, suffix, lang):
    if kind == "audio":
        import speech
        return speech.transcribe(raw, suffix, lang)
    if kind == "image":
        import image_text
        return image_text.recognize(raw, suffix, lang)
    raise ValueError("附件类型不支持。")


class Batch:
    def __init__(self, previous, current):
        self.remaining = MAX_MEDIA
        self.until = time.monotonic() + MAX_WALL
        self.current = current
        self.cache = {(m["id"],p["key"]):p["text"] for m in previous
                      for p in m.get("parts",[]) if p.get("key")}

    def prepare(self, item, result):
        lang = item.get("language", "auto")
        if not isinstance(lang,str) or lang not in LANGUAGES:
            raise ValueError("不支持该语音语言。")
        stats = result["media"] = dict(audio=0, image=0, failed=0, skipped=0, reused=0)
        keys = {}

        def warn(text):
            if text not in result["warnings"] and len(result["warnings"])<5:
                result["warnings"].append(text)

        def recognize(mid, suffix, read):
            kind = ("audio" if suffix in importer.AUDIO_SUFFIXES else
                    "image" if suffix in importer.IMAGE_SUFFIXES else None)
            if not kind or item.get(kind) is not True:
                stats["skipped"] += 1
                return None
            if not self.current():
                raise ValueError("清空后已取消本批识别。")
            if not self.remaining or time.monotonic() >= self.until:
                stats["skipped"] += 1
                warn("本批达到 40 个附件或识别时间上限。请拆分后导入。")
                return None
            try:
                raw = read()
                language = lang if kind == "audio" else "auto"
                key = hashlib.sha256((kind+":"+language+":"+suffix).encode()+raw).hexdigest()
                text = self.cache.get((mid,key))
                if text is None:
                    self.remaining -= 1
                    text = run(kind, raw, suffix, language).strip()
                    if not text or len(text)>16000 or "\x00" in text:
                        raise ValueError("没有可用的识别文字，或内容过长。")
                    text.encode("utf-8")
                    self.cache[mid,key] = text
                    stats[kind] += 1
                else:
                    stats["reused"] += 1
                keys.setdefault((mid,kind,text),[]).append(key)
                return kind,text
            except ValueError as exc:
                stats["failed"] += 1
                # Decoders may have their own error strings. Use only short localized messages.
                why = str(exc)
                if not (why and len(why)<95 and any('\u4e00'<=ch<='\u9fff' for ch in why)
                        and '/' not in why and '\\' not in why and '\n' not in why):
                    why = "未能读取附件或识别有效文字，请核对格式。"
                warn(why)
            except Exception:
                stats["failed"] += 1
                warn("本机识别未完成，请检查组件后重新导入。")
            return None

        def tag(records):
            for m in records:
                for p in m.get("parts",[]):
                    matches = keys.get((m["id"],p["kind"],p["text"]))
                    if matches:
                        p["key"] = matches.pop(0)
        return recognize, tag


def augment(old, incoming):
    """An import with fewer enabled recognizers must never erase earlier results."""
    if not incoming.get("parts"):
        return False
    parts = {p["index"]: p for p in old.get("parts", [])}
    parts.update({p["index"]: p for p in incoming["parts"]})
    rows = [parts[k] for k in sorted(parts)]
    if rows == old.get("parts"):
        return False
    caption = incoming.get("caption", "")
    old.update(caption=caption, parts=rows, media=rows[0]["kind"],
               text="\n".join(filter(None,[caption]+[p["text"] for p in rows])))
    return True
