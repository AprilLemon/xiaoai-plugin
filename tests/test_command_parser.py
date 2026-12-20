from app.command_parser import parse_command


def test_play_command_strips_wake_word_and_prefix():
    parsed = parse_command("小爱同学 播放歌曲 小蝌蚪找妈妈")
    assert parsed.intent == "play"
    assert parsed.query == "小蝌蚪找妈妈"


def test_unknown_phrase_is_ignored():
    assert parse_command("今天天气怎么样").intent == "ignore"


def test_stop_command_is_intercepted():
    assert parse_command("小爱同学停止播放").intent == "stop"
