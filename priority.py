"""Offline, non-exclusive attention cues. A payment mention never verifies a transfer."""
import re
from unicodedata import normalize


# Fold only the cue vocabulary; the source text is never transformed or returned.
_FOLD = str.maketrans(dict((
    "願愿 買买 尋寻 購购 預预 報报 價价 錢钱 確确 認认 請请 復复 覆复"
    " 轉转 賬账 帳账 匯汇 費费 盡尽 於于 點点 時时 間间 訂订 應应 週周"
    " 過过 給给 繳缴 號号 內内 麼么 嗎吗 遲迟 軟软 體体 務务 幫帮 額额"
    " 結结 問问 開开 償偿 廠厂 單单 歐欧 幣币 鎊镑 誰谁 記记 無无 須须"
    " 標标 電电 臺台 個个 來来 煩烦 詢询 總总 薦荐 發发 採采 饋馈 項项 據据"
    " 沒没 後后 閱阅 鐘钟 塊块"
).split()))
# Preserve thousands separators and decimal points inside a number.
_CLAUSE = re.compile(r"[。!?;\n]+|[,.](?!\d)|\b(?:but|however|pero|porém|mais|aber|jedoch)\b|但是|不过")
_MONEY = re.compile(
    r"(?:[$€£¥₹₩]|(?<![a-z])(?:usd|hkd|gbp|eur|cny|rmb|jpy|inr|sgd|aud|cad|twd))\s?\d"
    r"|\d\s?(?:(?:美|港|欧|澳|加|日|台|新台|新加坡)?元|人民币|港币|美金|英镑|块钱"
    r"|(?:usd|hkd|gbp|eur|cny|rmb|jpy|inr|sgd|aud|cad|twd|dollars?|euros?)\b)")
_INTENT = re.compile(
    r"愿意.{0,12}(?:付|买|订阅|采购|出价)|(?:想|打算|准备|需要)(?:要)?(?:购|买|采购|订购)"
    r"|\b(?:willing to|ready to|would|could|can|happy to|prepared to) (?:pay|buy|purchase)\b")
_LEAD = re.compile(
    r"求购|寻求合作|找合作|寻找|在找|急需|求推荐|招标|招募|招聘|有偿|外包|采购需求|预算|谁能帮"
    r"|(?:有没有|需要|想要|求一个).{0,15}(?:工具|插件|服务|方案|软件|软体|供应商|厂家|开发者)"
    r"|\b(?:looking for|seeking|hiring|paid gig|budget|request for proposals?|need (?:a|an))\b")
_QUOTE = re.compile(
    r"报价|询价|出价|单价|价格|多少钱|怎么收费|总价|价目表|估价|开价|费用多少|折后价"
    r"|\b(?:quotations?|quotes?|pricing|prices?|unit cost|cost estimate|how much|rfq)\b")
_PAY = re.compile(
    r"付款|汇款|打款|收款|已付|待付|未付|请付|支付|转账|到账|尾款|款项|欠款|缴费|订金|定金|退款|收据|结清|付清"
    r"|(?:已收|收到).{0,6}(?:款|转账|汇款)"
    r"|\b(?:payments?|paid(?! gig)|unpaid|refund(?:ed)?|invoices?|deposits?|remittance|receipts?|bank transfer|please pay|amount due|balance due)\b")
_DEADLINE = re.compile(
    r"截止|最后期限|最迟|不晚于|最晚|限期|到期|交付日期|交稿日期"
    r"|(?:今天|明天|后天|今晚|明晚|周[一二三四五六日天末]|星期[一二三四五六日天]|月底|年底|\d{1,2}[日号]|\d{1,2}[:点]\d{0,2}).{0,10}?(?:之?前|以内|内交|交付|提交|交稿)"
    r"|(?:\d{1,4}|[一二三四五六七八九十两]+)(?:小时|分钟|天|周|个月)内"
    r"|\b(?:deadline|due (?:by|on|today|tomorrow|date)|no later than|past due|overdue|end of day|eod|cob)\b"
    r"|\b(?:by|due|before) (?:next |this )?(?:\d|(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?"
    r"|sat(?:urday)?|sun(?:day)?|today|tomorrow|tonight|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may"
    r"|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b)"
    r"|\bwithin \d{1,4} (?:hours?|days?|weeks?)\b")
_REPLY = re.compile(
    r"(?:请|麻烦|等你|记得|尽快|务必|需要你|能否|可以|盼|待).{0,22}?(?:回复|回信|回我|答复|确认|告知|反馈|回电|回应)"
    r"|(?:回复|回信|确认|答复|回我)(?:一下|我|吗|收到)|等你消息|请问.{1,35}(?:吗|呢|如何|能否)|(?:请|麻烦).{0,8}给我答复"
    r"|\b(?:please|pls|kindly|can you|could you|would you|need you to|awaiting|waiting for|let me know).{0,28}?"
    r"(?:reply|respond|answer|response|confirm|feedback|get back|let (?:me|us) know)\b"
    r"|\b(?:rsvp|let (?:me|us) know|reply by|reply requested|response required|please advise)\b")
_NO_LEAD = re.compile(
    r"(?:不|没|无[需须]|不用|没有|取消|拒绝|停止|暂缓).{0,5}(?:愿意|付费|买|采购|找|需要|招|预算|外包)"
    r"|\b(?:no|not|never|cannot|can't|won't|don't|no longer) (?:\w+ ){0,2}(?:pay|buy|need|looking|hiring|budget|seeking)\b")
_NO_QUOTE = re.compile(r"(?:不|无[需须]|不用|取消|拒绝|暂无).{0,4}(?:报价|询价|价格)|\bno (?:quote|quotation|price)\b")
_NO_PAY = re.compile(r"(?:不用|无[需须]|不必|不要|不需要|不需).{0,5}(?:付款|支付|转账|打款)|\bno payment (?:needed|required)\b")
_NO_DEADLINE = re.compile(r"(?:没有|暂无|取消|无|不限).{0,3}(?:截止|期限|到期)|\bno (?:due date|deadline)\b")
_NO_REPLY = re.compile(
    r"(?:不用|不需|无[需须]|不必|不要|别|已|刚刚|不再需要).{0,8}(?:回|答复|反馈|确认)|(?:回复|答复|确认)过"
    r"|\b(?:already (?:replied|confirmed|responded)|no (?:need to )?(?:reply|response|confirmation)|do not (?:reply|respond)|don't (?:reply|respond))\b")
_ORDER = ("商机", "报价", "付款", "截止日期", "需回复")

# Spanish, Portuguese, French and German. Keep explicit business nouns so
# "busco mis llaves" or "suche meinen Schlüssel" is not a sales lead.
_LATIN = re.compile("[a-z]")
_ACCENTS = str.maketrans("áàâãäéèêëíìîïóòôõöúùûüçñ", "aaaaaeeeeiiiiooooouuuucn")
_CUES = {
    "intent": (
        r"(?:dispuest[oa]s? a|dispost[oa]s? a|pretendo|quiero|queremos|quero|necesito|preciso) (?:pagar|comprar|contratar)"
        r"|pagaria(?:mos)?|je paierais|pret(?:e|s|es)? a (?:payer|acheter)"
        r"|(?:wurde|wurden|mochte|mochten|bereit zu) (?:zahlen|bezahlen|kaufen)|(?:wurde|wurden) \d[\d.,]{0,12} ?(?:€|euro) (?:zahlen|bezahlen)"),
    "lead": (
        r"(?:busc[oa]|buscamos|esto(?:y|u) buscando|estamos buscando|necesit(?:o|amos)|procur[oa]|procuramos|procura de|precis(?:o|amos) de)"
        r" (?:u(?:n[ao]?|ma?) )?(?:proveedor|fornecedor|desarrollador|desenvolvedor|agencia|programador|"
        r"disenador|designer|fabricante|software|herramienta|ferramenta|socio|parceiro|servicio|servico)s?"
        r"|(?:cherche|recherche|(?:re)?cherchons|besoin d') ?(?:un |une |des )?(?:fournisseur|developpeur|prestataire|outil|agence|partenaire)s?"
        r"|(?:suche[n]?|brauche[n]?) (?:eine[nr]? )?(?:anbieter|entwickler|lieferant(?:en)?|agentur|software|tool|partner)"
        r"|(?:wir suchen|je recherche|buscamos|procuramos) (?:freelancers?|freelances?)"),
    "quote": (
        r"precios?|cotizacion(?:es)?|presupuestos?|cuanto cuesta|cuanto cobran"
        r"|precos?|cotac(?:ao|oes)|orcamentos?|quanto custa"
        r"|devis|tarifs?|(?<!grand )prix (?:unitaire|total|par|de)|(?:quel est|quel|le|votre|les) prix|combien (?:ca )?coute"
        r"|(?:einzel|stuck|gesamt)?preis(?:e)?|kostenvoranschlag|wie viel kostet|angebot(?:spreis)?"),
    "pay": (
        r"pagos?|pagamentos?|pagad[oa]s?|paguei?|he pagado|facturas?|faturas?|transferencia(?: bancaria)?"
        r"|comprovante|recibo de pago|reembolso|por favor (?:paga|pague|pagar)"
        r"|paiements?|(?:ai|a|avez|avons) paye|factures?|virements?|remboursement|merci de payer"
        r"|zahlung(?:en)?|bezahlt|uberwiesen|uberweisung(?:en)?|rechnung(?:en)?|quittung|erstattung|bitte (?:be)?zahlen"),
    "deadline": (
        r"fecha limite|fecha de entrega|plazo (?:maximo|de entrega)|vence|vencimiento|data limite|prazo(?: final)?|vencimento"
        r"|(?:antes (?:de |del )?|hasta (?:el )?|a mas tardar (?:el )?|ate (?:a |o |dia )?)"
        r"(?:\d{1,4}|hoy|manana|lunes|martes|miercoles|jueves|viernes|sabado|domingo|hoje|amanha|segunda|terca|quarta|quinta|sexta)"
        r"|date limite|echeance|au plus tard|(?:avant |d'ici |jusqu'au? )(?:le |la )?"
        r"(?:\d{1,4}|aujourd'hui|demain|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)"
        r"|(?:zahlungs|abgabe)?frist|fallig|spatestens|(?:bis |vor )(?:zum |am )?"
        r"(?:\d{1,4}|heute|morgen|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)"),
    "reply": (
        r"(?:por favor |puede[sn]? |podria[sn]? |podem? |poderia[m]? |favor de )"
        r"(?:confirm(?:a|e|ar)|respond(?:a|e|er)(?:me|nos)?|contesta(?:r)?)"
        r"|(?:confirm[ae]|respond[ae]|contesta)(?= (?:(?:\w+ ){0,4}por favor|antes|hasta|ate)\b)|respondeme|confirmame"
        r"|(?:espero|aguardo) (?:tu |su |sua )?(?:respuesta|resposta|retorno)"
        r"|(?:merci de |veuillez |pouvez[- ]vous |pourriez[- ]vous |peux[- ]tu )(?:me |nous )?(?:confirmer|repondre)"
        r"|(?:confirmez|repondez) (?:moi|svp)|j'attends (?:ta|votre) reponse"
        r"|(?:bitte |konnen sie |kannst du )(?:mir |uns )?(?:antwort(?:e|en)|bestatig(?:e|en)|ruckmeldung)"
        r"|(?:antwort(?:e|en)|bestatig(?:e|en)) (?:sie )?bitte|bitte um (?:antwort|ruckmeldung|bestatigung)"),
}
_INTERNATIONAL = re.compile(r"\b(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _CUES.items()) + r")\b")
_NEGATIONS = {
    "lead": re.compile(r"\b(?:(?:no|nao|nicht|ne|pas) (?:\w+ ){0,3}(?:busco|buscamos|necesito|procur[oa]|preciso|"
                       r"pagaria|dispuest[oa]|dispost[oa]|pagar|comprar|cherche|recherche|pret|suche|zahlen|bezahlen|buscando)"
                       r"|(?:cherche|recherche|suche|suchen) (?:pas|kein\w*)|pas besoin)\b"),
    "quote": re.compile(r"\b(?:(?:sin|sem|no|nao|pas de|kein\w*) (?:\w+ ){0,3}"
                        r"(?:precio|cotizacion|presupuesto|preco|cotacao|orcamento|devis|tarif|preis|angebot))\b"),
    "pay": re.compile(r"\b(?:(?:no|nao) (?:se |es |e )?(?:requiere|precis(?:a|amos)|necesita|necesario|necessario)"
                      r" (?:\w+ ){0,2}(?:pago|pagamento|pagar)|(?:sin|sem|aucun|pas de|kein\w*) (?:pago|pagamento|paiement|zahlung)"
                      r"|(?:pago|pagamento|paiement|zahlung) (?:no|nao|non|nicht) (?:es |e )?(?:necesario|necessario|requerido|requis|erforderlich|notig))\b"),
    "deadline": re.compile(r"\b(?:sin|sem|no hay|nao ha|pas de|aucune|kein\w*) (?:fecha limite|plazo|prazo|date limite|echeance|frist)\b"),
    "reply": re.compile(r"\b(?:(?:no|nao) (?:\w+ ){0,3}(?:responda|responde|confirmar|confirma|confirme|confirmes|responder|respuesta|resposta)"
                        r"|(?:pas|ne pas) (?:de )?(?:repondre|confirmer)|nicht (?:antworten|bestatigen)|keine (?:antwort|ruckmeldung))\b")
}


def _international(part):
    if not _LATIN.search(part):
        return ()
    latin = part.translate(_ACCENTS)
    if latin in {"bis morgen", "hasta manana", "ate amanha"}:
        return ()
    found = {m.lastgroup for m in _INTERNATIONAL.finditer(latin)}
    for key in tuple(found):
        category = "lead" if key == "intent" else key
        if _NEGATIONS[category].search(latin):
            found.discard(key)
            found.add("no_" + category)
    return found


def classify(text):
    """Classify bounded cues per clause to avoid suppressing unrelated requests."""
    value = normalize("NFKC", text).casefold().translate(_FOLD).replace("’", "'")
    # A courtesy phrase flanking a comma belongs to the request next to it.
    if "por favor" in value:
        value = re.sub(r"\bpor favor\s*,\s*", "por favor ", value)
        value = re.sub(r",\s*por favor\b", " por favor", value)
    kinds = set()
    for part in _CLAUSE.split(value):
        part = " ".join(part.split())
        if not part:
            continue
        cues = _international(part)
        intent = bool("intent" in cues or _INTENT.search(part))
        money = bool(_MONEY.search(part))
        payment = bool("pay" in cues or _PAY.search(part) or (money and re.search(r"已收|收到|已转|付了|已汇|已打|已缴", part)))
        denied = bool("no_lead" in cues or _NO_LEAD.search(part))
        if (intent or "lead" in cues or _LEAD.search(part)) and not denied:
            kinds.add("商机")
        quoted_amount = money and not (payment or intent or denied or "no_pay" in cues)
        if (("quote" in cues or _QUOTE.search(part) or quoted_amount)
                and "no_quote" not in cues and not _NO_QUOTE.search(part)):
            kinds.add("报价")
        if payment and not intent and not _NO_PAY.search(part):
            kinds.add("付款")
        if ("deadline" in cues or _DEADLINE.search(part)) and not _NO_DEADLINE.search(part):
            kinds.add("截止日期")
        if ("reply" in cues or _REPLY.search(part)) and not _NO_REPLY.search(part):
            kinds.add("需回复")
    return [kind for kind in _ORDER if kind in kinds]
