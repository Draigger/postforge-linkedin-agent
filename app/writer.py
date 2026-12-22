"""Writes a LinkedIn post and checks it against rules a prompt alone cannot guarantee."""
import re
from pathlib import Path

from .llm import LLM, LLMError

ROOT = Path(__file__).parent.parent
MIN_WORDS, MAX_WORDS, MAX_TAGS, MAX_CHARS = 120, 220, 5, 3000

_KEYCAP = re.compile(r"[0-9]\ufe0f?\u20e3|\U0001f51f")
_TAG = re.compile(r"(?<!\w)#(\w+)")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_CTA = re.compile(r"\bcomments?\b|\blet me know\b|\btell me\b|\bdm me\b|\bfollow me\b|\bshare your\b|\bdrop (?:a|your)\b", re.I)

_STORY = re.compile(
    r"\b(?:yesterday|last (?:night|week|month|year|summer|winter)|(?:this|one) (?:morning|day),? i\b"
    r"|(?:\w+ )?(?:days?|weeks?|months?|years?) ago|(?:a|my|our|one) (?:client|customer|colleague|friend)s?)\b", re.I)


def system_prompt() -> str:
    profile = (ROOT / "profile.md").read_text(encoding="utf-8").strip()
    return (ROOT / "prompts" / "system.md").read_text(encoding="utf-8").replace("{profile}", profile)


def linkedin_length(text: str) -> int:
    """LinkedIn counts UTF-16 units, so most emoji count as two."""
    return len(text.encode("utf-16-le")) // 2


def count_words(text: str) -> int:
    plain = _TAG.sub("", _KEYCAP.sub("", text))
    return len(re.findall(r"\w+(?:['’-]\w+)*", plain))


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(_KEYCAP.sub("", text))}


def check(post: str, cta: bool, source: str) -> list[str]:
    issues = []
    words = count_words(post)
    if not MIN_WORDS <= words <= MAX_WORDS:
        issues.append(f"The post has {words} words. It should have {MIN_WORDS} to {MAX_WORDS}.")
    tags = _TAG.findall(post)
    if len(tags) > MAX_TAGS:
        issues.append(f"There are {len(tags)} hashtags. Use at most {MAX_TAGS}.")
    invented = sorted(_numbers(post) - _numbers(source))
    if invented:
        issues.append("These numbers were not in your notes: " + ", ".join(invented) + ".")
    stories = {m.lower() for m in _STORY.findall(post)} - {m.lower() for m in _STORY.findall(source)}
    if stories:
        issues.append("This may be a personal story you did not supply: " + ", ".join(sorted(stories)) + ".")
    has_cta = bool(_CTA.search(post))
    ends_with_question = re.search(r"\?\W*$", _TAG.sub("", post)) is not None
    if cta and not (has_cta or ends_with_question):
        issues.append("The comment prompt is missing.")
    if not cta and has_cta:
        issues.append("The post asks for a response, but you turned the comment prompt off.")
    if linkedin_length(post) > MAX_CHARS:
        issues.append(f"The post is over LinkedIn's limit of {MAX_CHARS} characters.")
    return issues


def clean(text: str) -> str:
    text = re.sub(r"^```\w*\n|\n```$", "", text.strip())
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"^#+\s+", "", text, flags=re.M)
    text = re.sub(r"^(?:here(?:'s| is) .{0,60}:|post:)\s*\n+", "", text, flags=re.I)
    return text.strip()


def write_post(llm: LLM | None, topic: str, cta: bool = False, proof: str = "") -> dict:
    source = f"{topic}\n{proof}"
    if llm is None:
        post = _demo(topic, cta)
        return {"post": post, "issues": check(post, cta, source)}
    messages = [{"role": "system", "content": system_prompt()},
                {"role": "user", "content": f"topic: {topic}\ncta_required: {'yes' if cta else 'no'}\n"
                                            f"proof_asset: {proof or 'none'}"}]
    best = None
    for _ in range(2):
        post = clean(llm.chat(messages, temperature=0.7)["content"])
        if post:
            issues = check(post, cta, source)
            if best is None or len(issues) < len(best["issues"]):
                best = {"post": post, "issues": issues}
            if not issues:
                break
            messages += [{"role": "assistant", "content": post},
                         {"role": "user", "content": "Rewrite the full post and fix these problems:\n- "
                          + "\n- ".join(issues) + "\nReturn only the post."}]
    if best is None:
        raise LLMError("The model returned an empty post. Please try again.")
    return best


def _demo(topic: str, cta: bool) -> str:
    subject = topic.strip().splitlines()[0][:90].rstrip(".")
    ending = "\n\nWhat would you add? Put it in the comments 👇" if cta else ""
    return f"""Most of us make this harder than it needs to be. 👀

I mean this: {subject}.

You read about it. You save a few articles. You plan to begin when things calm down. Then another month goes by and nothing has changed.

The shift is simple. Stop looking for the perfect plan, and look for the smallest version you can finish.

Here is a way to begin:

1️⃣ Write down the one part that annoys you most. Be specific. A clear problem is already half solved.

2️⃣ Pick a fix you could try this afternoon, using what you already have.

3️⃣ Use it on real work, not a pretend example. Real work shows you what is missing.

4️⃣ Keep what helped, drop what did not, and only then make it bigger.

Small and finished beats big and waiting. 🌱

Progress is usually quiet. It looks like one less thing to worry about on a busy day.{ending}

#Learning #Productivity #BuildInPublic"""
