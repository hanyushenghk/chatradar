"""AC-22. All conversations are synthetic. Run from chatradar/."""
import unittest
import engine
import priority


DAY = "2026-12-23"


def message(mid, text, day=DAY):
    return dict(id=mid, group="QA", at=day + "T08:00:00", text=text, sender="Test")


class ClassifyTest(unittest.TestCase):
    def test_demand_not_a_transfer(self):
        for text in ("[装箱清单] 如果能保留装箱清单的排版，每月愿意付 39 美元。",
                     "我願意每個月支付三十美元", "Looking for a developer",
                     "Would pay $15 if the prototype works", "求購一套工具。"):
            with self.subTest(text=text):
                self.assertEqual(priority.classify(text), ["商机"])
        for text in ("不愿意付 39 美元", "No longer looking for a tool",
                     "Not willing to pay $29", "取消招聘", "不需要这款软件"):
            with self.subTest(text=text):
                self.assertEqual(priority.classify(text), [])

    def test_quotes(self):
        for text in ("報價單 HK$1,800.00", "€30 / unit", "15 GBP per seat",
                     "ＵＳＤ　１７０", "Can you quote?", "需要詢價"):
            with self.subTest(text=text):
                self.assertEqual(priority.classify(text), ["报价"])
        for text in ("32 boxes", "请带 12 份合同", "不用报价单",
                     "pricey", "USD is an acronym", "appreciated"):
            with self.subTest(text=text):
                self.assertNotIn("报价", priority.classify(text))

    def test_payments(self):
        for text in ("帳款已匯款", "收到 200 元", "轉帳成功，請核對", "Payment received",
                     "Invoice unpaid", "Deposit: 500 USD", "未到账，请核对余额"):
            with self.subTest(text=text):
                self.assertEqual(priority.classify(text), ["付款"])
        for text in ("无须付款", "No payment required", "The painter won", "I can pay $49"):
            with self.subTest(text=text):
                self.assertNotIn("付款", priority.classify(text))

    def test_deadlines(self):
        for text in ("12月31日前提交", "24小时内交付", "今晚八点之前", "Due by Friday",
                     "Before 9am", "請於週五前提交", "最遲月底交件"):
            with self.subTest(text=text):
                self.assertIn("截止日期", priority.classify(text))
        for text in ("No deadline", "沒有截止日期", "去年12月31日", "Payment by money order"):
            with self.subTest(text=text):
                self.assertNotIn("截止日期", priority.classify(text))

    def test_replies_and_cancellations(self):
        for text in ("麻煩回覆", "请回复我", "待确认", "Could you confirm?", "Please let us know", "RSVP"):
            with self.subTest(text=text):
                self.assertIn("需回复", priority.classify(text))
        for text in ("无需回复我", "已回复过", "已確認過", "已經回覆我了", "Please do not reply",
                     "No response required", "I already replied", "谢谢大家"):
            with self.subTest(text=text):
                self.assertNotIn("需回复", priority.classify(text))

    def test_order_and_duplicates(self):
        self.assertEqual(priority.classify(
            "请周五前回复我，报价 200 美元。有外包需求。已付定金，明天截止。请确认尾款。"),
            ["商机", "报价", "付款", "截止日期", "需回复"])
        self.assertEqual(priority.classify("无需回复，但请周五前报价。"), ["报价", "截止日期"])


class ImportantTest(unittest.TestCase):
    def test_exclusion_day_and_single_source(self):
        text = "请在周三前报价"
        records = [message("b", text), message("a", text), message("a", text),
                   message("c", "广告已付款"), message("d", "已付款", "2026-12-22"),
                   message("e", "已付款", "2026-12-24")]
        brief = engine.build(records, DAY, {"exclude":["广告"]})
        self.assertEqual(brief["important"], [
            dict(id=i, kinds=["报价","截止日期"]) for i in ("a","b")])
        self.assertNotIn("important",engine.build(records,DAY,{"exclude":["广告","报价"]}))

    def test_one_lead_among_five_busy_topics(self):
        msgs = [message(str(i),f"[话题{i%5}] 讨论 {i}") for i in range(50)]
        msgs.append(message("lead","[装箱清单] 如果能保留装箱清单的排版，每月愿意付 39 美元。"))
        brief = engine.build(msgs,DAY,{})
        self.assertEqual(brief["important"],[dict(id="lead",kinds=["商机"])])
        self.assertNotIn("lead",[i for t in brief["topics"][:4] for i in t["ids"]])

    def test_no_limit_on_source_list(self):
        important = engine.build([message(str(i),"请尽快回复我") for i in range(120)],DAY,{})["important"]
        self.assertEqual(len(important),120)
        self.assertTrue(all(row["kinds"] == ["需回复"] for row in important))


if __name__ == "__main__":
    unittest.main()
