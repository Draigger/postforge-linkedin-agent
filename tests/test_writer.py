import pytest

from app.llm import LLMError
from app.writer import _demo, check, clean, count_words, linkedin_length, write_post

FILLER = "word " * 130


class FakeLLM:
    def __init__(self, *posts):
        self.posts, self.seen = list(posts), []

    def chat(self, messages, **_):
        self.seen.append(list(messages))
        return {"content": self.posts.pop(0)}


def test_good_post_has_no_issues():
    assert check(FILLER + "1️⃣ 2️⃣ #a #b", False, "topic") == []


def test_catches_length_tags_and_missing_prompt():
    issues = " ".join(check("short #a #b #c #d #e #f", True, ""))
    assert "words" in issues and "6 hashtags" in issues and "comment prompt" in issues


def test_catches_invented_numbers_only():
    assert "95" in check(FILLER + "95% of teams", False, "topic")[0]
    assert check(FILLER + "saved 1,200 hours", False, "We saved 1200 hours") == []


def test_catches_unwanted_prompt():
    assert check(FILLER + "Tell me in the comments", False, "")


def test_numbered_emoji_and_tags_are_not_words():
    assert count_words("1️⃣ don't stop #Tag") == 2


def test_emoji_count_double():
    assert linkedin_length("a👀") == 3


def test_clean_strips_chatter_and_markdown():
    assert clean("Here is your post:\n\n**Hello** there") == "Hello there"


def test_rewrites_once_with_the_problems():
    llm = FakeLLM("too short", FILLER)
    assert write_post(llm, "topic")["issues"] == []
    assert "too short" in str(llm.seen[1]) and "Rewrite" in llm.seen[1][-1]["content"]


def test_keeps_the_better_draft():
    out = write_post(FakeLLM("short but fine", "short 99 #a #b #c #d #e #f"), "topic")
    assert out["post"] == "short but fine" and out["issues"]


def test_empty_output_is_an_error():
    with pytest.raises(LLMError):
        write_post(FakeLLM("", " "), "topic")


@pytest.mark.parametrize("cta", [True, False])
def test_demo_post_follows_the_rules(cta):
    assert check(_demo("Finishing side projects", cta), cta, "Finishing side projects") == []


def test_catches_made_up_stories():
    assert "story" in check(FILLER + "Last week I met a client", False, "topic")[0]
    assert check(FILLER + "Last week I shipped", False, "I shipped it last week") == []


def test_closing_question_counts_as_a_comment_prompt():
    assert check(FILLER + "What will you finish? 👇\n\n#a #b", True, "") == []
