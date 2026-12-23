"""Independent, synthetic fixtures for the local daily brief contract."""
import copy
import unittest

from engine import build


DAY = "2026-12-21"


def msg(number, text, group="Study", date=DAY, clock="10:30:00"):
    return dict(id=str(number), text=text, group=group, sender="Sam", at=date + "T" + clock)


class DailyBrief(unittest.TestCase):
    def test_empty_and_future(self):
        result = build([msg(1, "请处理新订单", date="2026-12-22")], DAY, {})
        self.assertEqual(result, dict(count=0, hourly=[0] * 24, groups=[], topics=[], tasks=[], dormant=[]))

    def test_day_boundaries_counts_and_immutable_inputs(self):
        messages = [
            msg(1, "周末徒步安排", clock="23:59:59"),
            msg(2, "周末徒步安排", clock="00:00:00"),
            msg(2, "周末徒步安排", clock="00:00:00"),
            msg(3, "SEO 试验结果", "Research", clock="00:04:59"),
            msg(4, "申请在家办公", date="2026-12-20"),
        ]
        saved = copy.deepcopy(messages)
        result = build(messages, DAY, {})
        self.assertEqual(messages, saved)
        self.assertEqual(result, build(reversed(messages), DAY, {}))
        self.assertEqual(result["hourly"], [2] + [0] * 22 + [1])
        self.assertEqual(result["count"], 3)
        self.assertEqual([g["count"] for g in result["groups"]], [2, 1])
        self.assertEqual(result["topics"][0]["ids"], ["2", "1"])
        self.assertEqual(result["topics"][0]["unique"], 1)

    def test_tagged_cross_group_summary_and_evidence(self):
        rows = [
            msg(1, "[排期变更] 交付计划调整到下周一。"),
            msg(2, "[排期变更] 另外一个方案是本周四。"),
            msg(3, "转发：[排期变更] 交付计划调整到下周一。", "Product"),
            msg(4, "【排期变更】开发测试大概需要两天时间。", "Product"),
        ]
        item, = build(rows, DAY, {})["topics"]
        self.assertEqual(item["title"], "排期变更")
        self.assertEqual(item["summary"], "交付计划调整到下周一。 开发测试大概需要两天时间。")
        self.assertEqual(item["unique"], 3)
        self.assertEqual(item["ids"], ["1", "2", "3", "4"])
        self.assertEqual(item["groups"], ["Study", "Product"])
        self.assertEqual(item["history"][0]["ids"], item["ids"])

    def test_multilingual_untagged_stable_anchor_and_order(self):
        old = msg(1, "New AI video tool is available", date="2026-12-20")
        today = [
            msg(2, "AI 视频工具哪种适合批量做字幕？"),
            msg(3, "AI视频工具哪种适合批量做字幕？", "Editing"),
            msg(4, "Willing to pay $29 for AI video captions.", "Editing"),
            msg(5, "AI 图片如何去掉背景？"),
        ]
        earlier = build([old] + today, "2026-12-20", {})["topics"][0]
        brief = build(today + [old], DAY, {"keywords": ["AI 视频", "AI video"]})
        item = brief["topics"][0]
        self.assertEqual(len(brief["topics"]), 2)
        self.assertEqual(earlier["id"], item["id"])
        self.assertEqual(item["ids"], ["2", "3", "4"])
        self.assertEqual(item["unique"], 2)
        self.assertEqual(item["hits"], ["AI 视频", "AI video"])
        self.assertEqual(item["kind"], "opportunity")
        self.assertEqual([h["date"] for h in item["history"]], ["2026-12-20", DAY])
        self.assertEqual(len(earlier["history"]), 1)
        self.assertNotIn("$29", earlier["summary"])
        self.assertEqual(brief["topics"][1]["summary"], today[3]["text"])

    def test_group_local_summary(self):
        rows = [msg(1, "Shopify 商品图片处理"), msg(2, "Shopify 遇到库存问题", "Product")]
        brief = build(rows, DAY, {})
        self.assertEqual(len(brief["topics"]), 1)
        self.assertEqual({g["name"]: g["summary"] for g in brief["groups"]},
                         {"Study": rows[0]["text"], "Product": rows[1]["text"]})

    def test_untagged_followup_same_group_and_short_window_only(self):
        rows = [msg(1, "Shopify 商品图片处理，希望导出白底图。", clock="09:00:00"),
                msg(2, "这批图要保留两种尺寸。", clock="09:15:00"),
                msg(3, "这个插件需要测试。", "Other", clock="09:16:00"),
                msg(4, "这个版本还要再检查。", clock="10:00:00"),
                msg(5, "这个方案还得等等。", date="2026-12-22", clock="09:05:00")]
        topic = build(rows, DAY, {})["topics"][0]
        self.assertEqual(topic["ids"], ["1", "2"])
        self.assertEqual(topic["title"], "Shopify 商品图片处理")
        self.assertEqual(len(build(rows, "2026-12-22", {})["topics"][0]["history"]), 1)

    def test_user_interest_terms_exclusion_and_undo(self):
        rows = [msg(1, "有意向报名冬令营的家长请确认。"),
                msg(2, "冬令营准备清单", "Parents"),
                msg(3, "广告，冬令营今天截止", "Ads"),
                msg(4, "Email 可正常使用"),
                msg(5, "C++ 最新版本")]
        prefs = dict(keywords=["冬令营", "AI", "C++", ".*", "ｃ++", ""], exclude=["广告"])
        brief = build(rows, DAY, prefs)
        self.assertEqual(brief["count"], 5)
        self.assertEqual(brief["groups"][-1]["summary"], "已按偏好过滤")
        self.assertEqual([t["id"] for t in brief["tasks"]], ["1"])
        self.assertEqual(brief["topics"][0]["ids"], ["1", "2"])
        self.assertEqual([t["hits"] for t in brief["topics"]], [["冬令营"], ["C++"], []])
        self.assertNotIn("广告", str(brief))
        prefs["exclude"] = []
        self.assertIn("3", build(rows, DAY, prefs)["topics"][0]["ids"])

    def test_follow_priority_dormant_and_cancel(self):
        rows = [msg(1, "今晚请确认问卷内容"), msg(2, "SEO 改版"), msg(3, "搜索流量回暖", "B")]
        topics = build(rows, DAY, {"keywords": ["SEO"]})["topics"]
        self.assertEqual(topics[0]["ids"], ["2", "3"])
        uid = topics[1]["id"]
        prefs = {"following": [uid], "keywords": ["SEO"]}
        self.assertEqual(build(rows, DAY, prefs)["topics"][0]["id"], uid)
        empty = build(rows, "2026-12-22", prefs)
        self.assertEqual(empty["topics"], [])
        self.assertEqual(empty["tasks"], [])
        self.assertEqual(empty["count"], 0)
        self.assertEqual({i["id"] for i in empty["dormant"]}, {t["id"] for t in topics})
        prefs["following"] = []
        self.assertEqual(build(rows, "2026-12-22", prefs)["dormant"], topics[:1])
        prefs["keywords"] = []
        self.assertEqual(build(rows, "2026-12-22", prefs)["dormant"], [])

    def test_cross_day_repeats_and_incremental_extracts(self):
        rows = [
            msg(1, "#Orion New release candidate available", date="2026-12-19"),
            msg(2, "Forwarded: #Orion New release candidate available", date="2026-12-20"),
            msg(3, "#Orion New release candidate available"),
            msg(4, "#Orion Released to customers", "Product"),
            msg(5, "#Orion Private future message", date="2026-12-24"),
        ]
        topic, = build(rows, DAY, {"keywords": ["candidate"]})["topics"]
        self.assertEqual(topic["kind"], "update")
        self.assertEqual(topic["summary"], rows[3]["text"])
        self.assertIn("与往日同文", topic["history"][1]["summary"])
        self.assertEqual([h["ids"] for h in topic["history"]], [["1"], ["2"], ["3", "4"]])
        self.assertNotIn("Private", str(topic))
        self.assertEqual(build(rows, "2026-12-22", {"keywords": ["candidate"]})["dormant"], [topic])

    def test_actions_attribution_and_completion_visibility(self):
        rows = [msg(1, "请把新版产品原型发给设计组。"),
                msg(2, "请把新版产品原型发给设计组。", "Forward"),
                msg(3, "Please send the quote by Friday.\nAttach the receipt.", "Product"),
                msg(4, "请问七点集合吗？"),
                msg(5, "申请在校住宿的流程是什么？")]
        brief = build(rows, DAY, {"done": ["1"]})
        self.assertEqual([task["id"] for task in brief["tasks"]], ["1", "3"])
        self.assertEqual(brief["tasks"][1]["group"], "Product")
        self.assertIn("receipt", brief["tasks"][1]["text"])
        self.assertEqual(brief["topics"][0]["kind"], "action")

    def test_long_history_small_dormant_selection(self):
        rows = [msg(n, "[主题%d] 项目回顾" % n, date="2026-12-10") for n in range(1200)]
        uid = build(rows[890:891], "2026-12-10", {})["topics"][0]["id"]
        brief = build(rows, DAY, {"following": [uid]})
        self.assertEqual(len(brief["dormant"]), 1)
        self.assertEqual(brief["dormant"][0]["ids"], ["890"])


if __name__ == "__main__":
    unittest.main()
