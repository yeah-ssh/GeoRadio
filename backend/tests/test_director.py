import asyncio

from app.director import P0, P1, P3, Director, Item


def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)


def make():
    played, stopped = [], []

    async def play(item, _):
        played.append(item)

    async def stop(i):
        stopped.append(i)

    return Director(play, stop), played, stopped


def test_priority_order_and_preemption():
    async def go():
        d, played, stopped = make()
        d.enqueue(Item(P3, "news", "news brief", "en"))
        await d.pump()
        assert d.current.kind == "news"
        d.enqueue(Item(P1, "answer", "answer", "en"))
        await d.pump()                       # P1 interrupts filler news
        assert d.current.kind == "answer" and stopped
        d.enqueue(Item(P3, "news", "later", "en"))
        await d.pump()                       # filler waits behind an answer
        assert d.current.kind == "answer"
        d.enqueue(Item(P0, "traffic", "jam!", "en"))
        await d.pump()                       # traffic alert interrupts anything below P0
        assert d.current.kind == "traffic"
        d.done(d.current.id)
        await d.pump()
        assert d.current.text == "later"
    run(go())


def test_done_sets_idle():
    async def go():
        d, _, _ = make()
        it = d.enqueue(Item(P1, "answer", "hi", "en"))
        await d.pump()
        assert d.talking
        d.done(it.id)
        assert not d.talking and d.idle_for() >= 0
    run(go())
