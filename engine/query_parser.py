import re


class QueryParser:
    """Parses natural language queries plus Telegram-style filters."""

    def __init__(self, query: str):
        self.raw: str = query
        self.channels: list[str] = []
        self.after: str | None = None
        self.before: str | None = None
        self.has_media: str | None = None
        self.keywords: str = query
        self._parse()

    def _parse(self):
        # :from@channel1 :from@channel2
        matches = re.findall(r":from@(\S+)", self.raw)
        if matches:
            self.channels = matches
            self.raw = re.sub(r":from@\S+", "", self.raw).strip()

        # :after YYYY-MM-DD
        m = re.search(r":after\s*(\d{4}-\d{2}-\d{2})", self.raw)
        if m:
            self.after = m.group(1)
            self.raw = re.sub(r":after\s*\d{4}-\d{2}-\d{2}", "", self.raw).strip()

        # :before YYYY-MM-DD
        m = re.search(r":before\s*(\d{4}-\d{2}-\d{2})", self.raw)
        if m:
            self.before = m.group(1)
            self.raw = re.sub(r":before\s*\d{4}-\d{2}-\d{2}", "", self.raw).strip()

        # Media filter
        if ":hasphoto" in self.raw:
            self.has_media = "photo"
            self.raw = self.raw.replace(":hasphoto", "")
        elif ":hasvideo" in self.raw:
            self.has_media = "video"
            self.raw = self.raw.replace(":hasvideo", "")
        elif ":hasaudio" in self.raw:
            self.has_media = "audio"
            self.raw = self.raw.replace(":hasaudio", "")
        elif ":haslink" in self.raw:
            self.has_media = "link"
            self.raw = self.raw.replace(":haslink", "")

        self.keywords = self.raw.strip()
        