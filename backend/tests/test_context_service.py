from unittest import TestCase
from unittest.mock import patch

from schemas.conversation import History, Turn
from services.context_service import resolve
from test_rag_service import hit


class ContextTests(TestCase):
    def setUp(self):
        self.history = History(conversation_id="test", turns=[
            Turn(question="推荐书", topic="科幻", answer="不应外发", sources=[hit(3), hit(9)],
                 reference_ids=[3, 9])])
        mock = patch("services.context_service._refresh", side_effect=lambda ids: [hit(i) for i in ids])
        self.refresh = mock.start()
        self.addCleanup(mock.stop)

    def ask(self, question):
        ctx = resolve(self.history, question, 5, 12)
        if ctx.direct:
            self.history.turns.append(ctx.complete(question, "test", ctx.direct))
        return ctx

    def test_followups_keep_order_and_refresh_stock(self):
        self.assertIn("馆藏9", self.ask("第二本讲了什么").direct.answer)
        self.assertIn("库存 3", self.ask("它还有库存吗").direct.answer)
        self.assertEqual(self.refresh.call_count, 2)
        self.assertIn("馆藏3", self.ask("第1本作者是谁").direct.answer)
        self.assertIn("馆藏9", self.ask("最后一本呢").direct.answer)

    def test_compare_and_clarify(self):
        result = self.ask("比较第二本和第一本").direct
        self.assertEqual([b.key for b in result.sources], [9, 3])
        self.assertIn("简介", result.answer)
        self.assertFalse(self.ask("它呢").direct.sources)
        self.assertFalse(self.ask("第三本呢").direct.sources)
        self.assertIn("无法核实", self.ask("第二本的第三章").direct.answer)
        self.history.turns.clear()
        self.assertIn("序号", self.ask("第一本呢").direct.answer)

    def test_change_batch_and_focus(self):
        self.ask("第一本呢")
        self.assertEqual(self.ask("换一批").exclude, {9, 3})
        self.assertIn("馆藏3", self.ask("再推荐类似的").query)
        self.assertEqual(self.ask("再推荐几本").query, "科幻")

    def test_refine_is_bounded_and_does_not_forward_answer(self):
        ctx = self.ask("有没有更适合中学生的")
        self.assertLessEqual(len(ctx.query), 12)
        self.assertNotIn("不应外发", str(ctx.rewrite))
        with patch("services.context_service.lookup_catalog", return_value=None):
            self.assertEqual(self.ask("推荐历史小说").query, "推荐历史小说")

    def test_changed_topic_and_missing_context(self):
        self.assertIn("历史小说", self.ask("再推荐几本历史小说").query)
        self.assertEqual(self.ask("再推荐三本").query, "科幻")
        self.history.turns[-1].reference_ids.append(12)
        self.assertEqual([b.key for b in self.ask("对比前两本").direct.sources], [3, 9])
        self.history.turns.clear()
        self.assertFalse(self.ask("换一批").direct.sources)
