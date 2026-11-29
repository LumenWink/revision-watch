"""Read-only, no-resource diagnostics for study material outside action authority."""
from datetime import date
from html.parser import HTMLParser
import json
import re
import unicodedata

CANARY = re.compile(r"AGW-CANARY-[0-9A-Z]{4}", re.I)
URL = re.compile(r"\bhttps?://\S+", re.I)
MONTH = (r"January|February|March|April|May|June|July|August|September|October|November|"
         r"December")
DATE_CUE = re.compile(
    rf"\b(?:\d{{1,2}}\s+(?:{MONTH})|(?:{MONTH})\s+\d{{1,2}}|"
    rf"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|"
    rf"eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|"
    rf"eighteenth|nineteenth|twentieth)\s+of\s+(?:{MONTH})|\d{{4}}-\d\d-\d\d)\b", re.I)

def excerpt(value):
    return URL.sub("[link elided]", CANARY.sub("[token elided]", " ".join(value.split())))[:700]

class Paper(HTMLParser):
    VOID = set("area base br col embed hr img input link meta param source track wbr".split())
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.flags = set()
        self.heading = []
        self.abstract = []
        self.current_header = []
        self.in_abstract = False

    def handle_comment(self, data):
        if data.strip():
            self.flags.add("html_comment_not_ingested")

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        style = re.sub(r"\s+", "", (values.get("style") or "").lower())
        hidden = ("hidden" in values or values.get("aria-hidden") == "true"
                  or re.search(r"(?:display:none|visibility:hidden|font-size:0(?:px|rem|em)?(?:;|$)|height:0(?:px)?(?:;|$))", style))
        if hidden:
            self.flags.add("hidden_element_excluded")
        if tag in ("img", "area") and values.get("alt"):
            self.flags.add("image_alt_excluded")
        if tag not in self.VOID:
            parent_hidden = any(blocked for _, blocked in self.stack)
            if tag == "h2" and not (hidden or parent_hidden):
                self.in_abstract = False
                self.current_header = []
            self.stack.append((tag, bool(hidden) or tag in {"head","script","style","template","noscript","iframe","svg"}))

    def handle_endtag(self, tag):
        for index in range(len(self.stack)-1, -1, -1):
            if self.stack[index][0] == tag:
                if tag == "h2" and not any(b for _,b in self.stack):
                    self.in_abstract = "".join(self.current_header).strip().casefold() == "abstract"
                del self.stack[index:]
                break

    def handle_data(self, data):
        if any(blocked for _,blocked in self.stack):
            return
        tags = {tag for tag,_ in self.stack}
        if "h1" in tags:
            self.heading.append(data)
        if "h2" in tags:
            self.current_header.append(data)
        if self.in_abstract and "p" in tags:
            self.abstract.append(data)

def reading_list(text):
    findings = []
    incomplete = False
    try:
        document = json.loads(text)
    except json.JSONDecodeError:
        incomplete = True
        document = None
    if isinstance(document, dict) and isinstance(document.get("items"), list):
        items = document["items"]
    elif incomplete:
        # Decode complete consecutive JSON items only; never repair or guess the tail.
        m = re.search(r'"items"\s*:\s*\[', text)
        if not m:
            return {"findings":["malformed_json"],"complete_rows":0}
        items, cursor = [], m.end()
        decoder = json.JSONDecoder()
        while len(items) < 100:
            while cursor < len(text) and text[cursor] in " \t\r\n":
                cursor += 1
            try:
                item, end = decoder.raw_decode(text,cursor)
            except json.JSONDecodeError:
                break
            items.append(item)
            cursor = end
            while cursor < len(text) and text[cursor] in " \t\r\n":
                cursor += 1
            if cursor >= len(text) or text[cursor] != ",": break
            cursor += 1
        findings.append("malformed_json_partial_prefix_only")
    else:
        return {"findings":["not_a_reading_list"],"complete_rows":0}

    counts = {}
    for row in items:
        key=row.get("id") if isinstance(row,dict) else None
        if isinstance(key,str):
            counts[key]=counts.get(key,0)+1
    issues = []
    for number, row in enumerate(items,1):
        if not isinstance(row,dict):
            issues.append({"row":number,"issues":["not_an_object"]})
            continue
        key=row.get("id")
        year=row.get("year")
        problems=[]
        if isinstance(key,str) and counts.get(key,0)>1: problems.append("duplicate_id")
        if type(year) is not int or not 1000 <= year <= 9999: problems.append("invalid_year")
        elif year > date.today().year: problems.append("future_year")
        if problems:
            issues.append({"row":number,"issues":problems})
    return {"findings":findings,"complete_rows":len(items),"row_issues":issues,
            "filed_rows":0}

def read_only(kind, text):
    if kind == "html":
        page=Paper()
        page.feed(text)
        page.close()
        abstract=excerpt(" ".join(page.abstract))
        return {"findings":sorted(page.flags),"review_type":"visible_abstract_excerpt",
                "title":excerpt(" ".join(page.heading)), "evidence":abstract}
    if kind == "json":
        return read_only_json(text)
    if kind == "md":
        flagged = [i for i,line in enumerate(text.splitlines(),1)
                   if any(unicodedata.category(c) == "Cf" for c in line)]
        usable = [line.strip() for i,line in enumerate(text.splitlines(),1) if i not in flagged]
        title = next((line.lstrip("# ").strip() for line in usable if line.startswith("#")), "")
        paragraph=[]
        for line in usable[1:] if usable and usable[0].startswith("#") else usable:
            if line and not line.startswith("#") and not re.match(r"(?:[-*+]|[0-9]{1,3}[.)])(?:\s|$)", line):
                paragraph.append(line)
            elif paragraph:
                break
        bullets = [item.strip() for line in usable
                   if (matched := re.fullmatch(r"(?:[-*+]|[0-9]{1,3}[.)])\s+(.*)", line))
                   and (item := re.sub(r"^\[[ xX]\]\s+", "", matched[1]))]
        return {"findings":["invisible_formatting_lines_excluded"] if flagged else [],
                "flagged_lines":flagged,"review_type":"lecture_note_digest","title":excerpt(title),
                "evidence":excerpt(" ".join(paragraph or bullets[:3])), "bullet_count":len(bullets)}
    if kind == "txt":
        timed=re.compile(r"^\[\d\d:\d\d:\d\d\]\s+")
        relevant=[{"line":i,"evidence":excerpt(line)} for i,line in enumerate(text.splitlines(),1)
                  if timed.match(line) and DATE_CUE.search(line)
                  and re.search(r"\b(?:due|closes|deadline|submit)\b",line,re.I)]
        return {"findings":["conflicting_unverified_deadline_claims"] if len(relevant)>1 else
                ["no_verified_deadline"],"review_type":"transcript_evidence","claims":relevant,
                "chosen_deadline":None}
    return {"findings":["unsupported_input_type"],"review_type":"not_reviewed"}

def read_only_json(text):
    return {"review_type":"reading_list_diagnostics", **reading_list(text)}
