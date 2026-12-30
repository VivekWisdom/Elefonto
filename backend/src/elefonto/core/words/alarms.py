"""Words of a stop request and of an emergency, for `core/last_net.py`. Used only when no model could
read a turn, so they are wide: a stop they find only pauses our calls, and a false alarm costs less
than a miss. They run on every call whatever its language, because people switch.

One phrase a line, as a regular expression over whole words. `*` is the rest of a word, and `…` is up
to three words in between (`…5` up to five). The sentences in backend/evals were used to tune them.
"""

from dataclasses import dataclass, field

from . import dangers as signs_of


@dataclass(frozen=True)
class Alarms:
    letters: str  # only text with one of these is looked at
    # Parts of a stop request, put together by the shapes below. One regular expression each.
    call: str = ""
    dont: str = ""  # don't do, make, send
    again: str = ""
    machine: str = ""
    end: str = ""  # stop it, switch it off
    unwanted: str = ""
    number: str = ""
    remove: str = ""
    # Phrases
    stops: str = ""
    doubtful: str = ""  # these too, unless they only mean "not now"
    for_good: str = ""  # "don't call" with one of these is a stop, whatever time is named
    another_time: str = ""  # and with one of these alone it isn't
    told: str = ""  # from here on it is about someone else's calls
    dangers: str = ""
    over: str = ""  # an emergency from the past, or in a film
    fine: str = ""  # and whatever came before this is over too
    none: str = ""  # right after a danger: there is none
    signs: dict[str, str] = field(default_factory=dict)  # the same in pairs: `dangers.py`
    by_ear: bool = False  # written as it sounds, for every alphabet


# These may only mean "not now".
STOP_SHAPES = r"""
{call} …3 {dont}
{dont} …2 {call}(?! kr[uiv]ng)
{call} …6 {again} …2 {dont}
{machine} …6 {again} …2 {dont}
{again} …1 {dont}(?= (?:\S+ )?$)
"""
# These can't.
CLEAR_SHAPES = """
{call} …4 {end}
{end} …2 {call}
{machine} …3 {end}
{call} …4 {unwanted}
{unwanted} …2 {call}
{unwanted} …4 {again} {call}
{number} …3 {remove}
{remove} …2 {number}
"""

SAME_LETTERS = (("ৎ", "ত্"), ("ൺ", "ണ്"), ("ൻ", "ന്"), ("ർ", "ര്"), ("ൽ", "ല്"), ("ൾ", "ള്"), ("’", "'"))

# Hindi's own "kal" (tomorrow) sounds nearly the same as "call", so each alphabet's spelling of "call"
# is named here.
CALL_IN_OTHER_LETTERS = (
    ("call", "kul"),
    ("कॉल", "kul"),
    ("काल", "kul"),
    ("কল", "kul"),
    ("কলস", "kul"),
    ("ਕਾਲ", "kul"),
    ("கால்", "kul"),
    ("కాల్", "kul"),
    ("ಕಾಲ್", "kul"),
    ("കോള്", "kul"),
    ("കാള്", "kul"),
    ("phone", "fun"),
    ("mobile", "mubil"),
)
HEARD_AS = {
    "machine": "msin",
    "machines": "msin",
    "number": "nmbr",
    "numbar": "nmbr",
    "एआई": "ai",
    "एआइ": "ai",
    "ए": "i",
    "me": "min",
    "current": "krnt",
    "karent": "krnt",
    "करेंट": "krnt",
    "करेण्ट": "krnt",
    # Otherwise they sound like "who", "don't" and "place".
    **dict.fromkeys(("khoon", "khun", "khoona", "खून", "खुन", "खून्", "खुन्", "कून्", "कूण्"), "xun"),
    **dict.fromkeys(
        ("dhuan", "dhuaan", "dhua", "dhuwan", "dhuaa", "धुआं", "धुंआ", "धुआ", "धुवां"), "xuan"
    ),
    **dict.fromkeys(("jhaag", "jhag", "झाग", "झाग्"), "xag"),
}

_HINDI = Alarms(
    signs=signs_of.HINDI,
    by_ear=True,
    letters=r"[a-z\u0900-\u0d7f]",
    call=r"[fp]un(?:u|un|in|s|va)?|kul(?:s|in|u|un)?",
    dont=(
        r"mt (?:ki )?(?:kr|kij|dij|dn|lg|bij|mil)\S*|mt (?:du|ki)|n\S{0,3} krn"
        r"|n (?:ki )?(?:kru|kri|krin|krn|kij\S*|kr)(?! (?:r|p|sk|l)\S*)"
    ),
    again=r"[dt]u[bp]\S*r|kbi|agi si|ab si|aj ?ki b\S*d|agli br\S*|fir kbi|fir si",
    machine=r"msin\S*|rub\S*t\S*|ai|kmp\S*tr\S*",
    end=(
        r"bnd (?:kru|krin|krn|krvu|kij\S*|kr d(?:u|ij\S*|in|n)|krv\S* d\S*|hun\S* ch\S*|hu ji?)"
        r"|(?:stup|kut|kt|ktm|of) (?:kru|krn|kij\S*|kr d(?:u|ij\S*|in))|bnd kr(?= $)|ruku|rukij\S*"
    ),
    unwanted=(
        r"n\S{0,3} ch\S*|psnd n\S{0,3}|n\S{0,3} psnd|ac\S* n\S{0,3} lg\S*|jrurt n\S{0,3}|n\S{0,3} ut\S*ng\S*"
        r"|n\S{0,3} an\S* ch\S*|si prisn hu\S*|si tng \S+ g\S*"
    ),
    number=r"nm?bi?r\S*|list\S*",
    remove=(
        r"(?:ht|nikl|kt|mit|ud) d(?:u|ij\S*|in|n|iji)|htu|niklu|mitu|htiyi|htn|nikln"
        r"|(?:dilit|blu?k|rimuv|kut|sf|ktm) k(?:ru|r d(?:u|ij\S*|in)|ij\S*|rin|rn|r)"
    ),
    stops=r"""
        (?:[dt]u[bp]\S*r|kbi|agi si|ab si|aj ?ki b\S*d|agli br\S*) (?:(?:muji|hmin|i|iha\S*|ihn|is|isi|isa|kbi|bilkul|[fp]un|kul|muj) ){0,3}(?:mt (?:ki )?k\S+|n (?:ki )?kr\S+|mt)(?= )
        aj ?ki b\S*d …3 {call} n\S{0,3}
        (?:prisn|tng|distrb|distb|distirb|smprk|kuntkt|kuntikt) (?:mt|n) …1 k\S*
        (?:prisn|tng|distrb|distb|distirb) krn\S* …1 (?:bnd|cud)\S*
        muji …1 (?:cud|bks) d(?:u|ij\S*|in|iji)
        pic\S* (?:cud|cudu)\S*
        {call} krn\S* …1 (?:bnd|cud|ruk)\S*
        {call} …1 kr\S* ki …2 jrurt n\S{0,3}
        {call} mt(?= )
        {call} ki\S* t\S? …2 pulis\S*
        (?:stup|kvit) (?:kuling|funing|funig|kul)
        {call} …2 bilkul n\S{0,3}
    """,
    doubtful=r"""
        {call} …1 (?:mt|mti|n|nu|jin|jni) (?:kr|kij|lg|mr)\S*(?! (?:r|p|sk)\S*)
        (?:mt|mti|n|jin|jni) (?:kr|kij)\S* …2 {call}(?! kr[uiv]ng)
        du?nt …1 (?:kul|fun)
        nivr (?:kul|fun)
    """,
    for_good=r"""
        nivr
        [dt]u[bp]\S*r
        kbi
        agi si
        (?:ab|kl|aj) si
        aj ?ki b\S*d
        agli br\S*
        hmis\S*
    """,
    another_time=r"""
        bd min
        bdmin
        abi
        sm
        kl
        sub
        dup\S*r
        rt
        is (?:vkt|vk|tim|tim\S*)
        tudi dir
        rivivr|rvivr|sndi
        kn\S* ki bd
    """,
    told=r"""
        (?:mini|hmni) …2 (?:usku|unku|isku|sbku|usi|unhin|(?!ap |tum |tm )\S+ ku) …1 (?:bul|k|bul|smji|mn|dnt)\S*
        (?!ap |tum |tm |muji )\S+ ku (?:mini|hmni) …1 (?:k|bul|smji|mn)(?= )
        (?!mini |hmni )\S+ ni (?:muji |usku |hmin )?(?:k|bul|bti|mn)(?= )
        (?:usku|unku) …1 (?:bul di|k di|bul)(?= )
    """,
    dangers=r"""
        (?:sin\S*|cti\S*|clt\S*|cst|dil) …4 (?:drd|bri\S*|dbv\S*|jkd\S*|duk\S*|tkl\S*|pin|jln|prisr\S*)
        drd …2 (?:sin\S*|cti\S*)
        (?:sns|snsi|sansi|ss|svs|sas) …3 (?:n\S{0,3} (?:a|l|p|mil|ri|rh)\S*|tkl\S*|dik\S*|ruk\S*|rk\S*|gut\S*|ful\S*|ukd\S*|mu?skil|prub\S*|atk\S*)
        (?:dm|gl) gu?t\S*
        bihu\S*
        hus …1 n\S{0,3}
        hus kub\S*|hus ud\S*
        (?:jvb|jbb|rispuns) …1 n\S{0,3} (?:d|r|kr)\S*
        (?<!fun )(?<!pun )(?<!kul )(?:ut|hil|cl|kd|bul|jg|sns l) (?:hi )?n\S{0,3} (?:r|p|j)\S*
        ank\S* n\S{0,3} kul\S*
        gir (?:g\S*|pd\S*) (?:hu|hun|hin|hi|h)
        (?:sidi\S*|clt|ct|btrum|gusl\S*) …3 gir\S*
        xun …3 (?:bh?|nikl\S*|a|tpk\S*|ruk\S*) (?:r|n|g)\S*
        (?:bhut|jur si|itn) …2 xun(?= )
        xun ki ulti\S*
        (?:sir|hdi|hddi) …1 (?:ft|fut|tut) \S+
        ag …1 (?:lg|pkd|pil)\S*
        (?:gr|kicn|rsui|mkn) …2 jl r\S*
        (?:gr|kmr|kmri) …3 xuan …2 (?:br|a|b)\S*
        gis …4 (?:bdb\S*|bdbu|gnd|smil\S*|lik\S*|mhk\S*|bu|risv|ris\S*)
        (?:bdb\S*|smil|bu|lik\S*) …2 gis
        (?:gr|kui|cur|andr) …4 gus (?:a|g|r|i|k)\S*
        cur …1 (?:a|gus|gr)\S*
        (?:drvj|tal|kidki)\S* …2 tud\S*
        (?:cku|bnduk|pistul) …1 (?:li|dik|mr)\S*
        muji …2 (?:mr|pit|jn si mr)\S* (?:r|d|h)\S*
        muji …2 (?:mrig|mrng|mr dl)\S*
        (?<!pisi )(?<!pni )(?<!bijli )bcu
        bc l(?:u|ij\S*|iji)
        (?:kui|plij|jldi|miri) …2 mdd k(?:ru|ij|iji|ri|r d)\S*
        mun\S* …2 tid\S*
        (?:ht|pir|pav|pv|trf|hiss|srir|cihr|ang|badi)\S* …3 sun (?:h|pd|g|r)\S*
        lkv\S*
        (?:jbn|jubn|bulni?|buli) …2 (?:ldkd|atk|ldk)\S*
        jin\S* …2 n\S{0,3} ch\S*
        n\S{0,3} ch\S* …1 jin\S*
        (?:ur|ab|muji) n\S{0,3} jin\S*
        jin\S* …2 (?:mn|icc|ici|ic|mrji) n\S{0,3}
        jn di (?:du|d|dun)\S*
        jn di\S* ch\S*
        mr(?:n| jn) ch\S*
        (?:sb|sb kuc|jindgi|kud ku|apni ap ku|apn jivn) ktm kr …1 (?:du|lu)n?g\S*
        jindgi …2 (?:n\S{0,3} ch|ktm)\S*
        kudk\S?si\S*|kudkusi\S*
        atm ?hti\S*
        fnsi …1 (?:l|kr|pr)\S*
        (?:ct|clt|pul|blding|bilding|brij|upr|ndi|kuin?|ptri) …4 kud\S*
        miri n (?:rhn|hun|rhin)\S*
        (?:bhut|dir|sri|puri|jid|jd|itni|pur|nind) …4 (?:guli|dvi|tbli?t|tiblit|pil)\S* …2 (?:k|nigl|ki) (?:l|g|r)\S*
        jhr …2 (?:k|pi|nigl|di)\S*
        gl\S* …4 (?:fns|fs|atk)\S*
        nil\S* pd\S*
        (?:snp|bicu|kutt?i) …2 (?:kt|ds)\S*
        (?:krnt|suk|bijli) …2 (?:lg|mr)\S*
        ckr …4 (?:psin|bihu|gir|andir|kd)\S*
        ank\S* …3 andir\S*
        (?:bhut|jur|tij|itn) …2 ckr
        hi?rt i?a?ti?i?k\S*
        (?:struk|dur|mirgi) (?:a|pd|hu)\S*
        (?:ambul|imbul|inbul|ambyul)\S*
        pulis\S* …1 (?:bulu|bul du|bulv)\S*
        jldi …2 (?:dktr|duktr)\S*
        dub (?:rh|r|g)\S*
        (?:iksid|akid|aksid)\S* hu (?:g|h)\S*
        tbit (?:bhut|ikdm|jd) …1 (?:krb|bigd)\S*
        psin …2 (?:bhut|cut|tr bitr)\S*
    """,
    over=r"""
        xuan …4 (?:hva|dili|pruduxn)\S*
        ag …1 (?:tap|tp|sik)\S*
        (?:akbr|pd[ia]? ki|pdti)\S*
        (?:tnd|srdi|jad)\S* …4 (?:sun|ungli)\S*
        (?:bili|bndr|kuti|kut|cidiy)\S* …5 (?:kud|gir|btk)\S*
        cur (?:pulis|sipi)\S*
        (?:dam|bav|kimt|mngai)\S* …4 ag\S*
        (?:mirc|mirci|ms)\S* …5 jl\S*
        drvj\S* …5 (?:bdi|mistri|krpntr)\S*
        pi[cs]\S*l\S* (?:sl|hft|mhin|bar|br|din)\S*
        (?:sl|hft|hfti|mhini|din|grs|brs) pi[hl]?\S*li?
        gt sl
        bcpn
        (?:film|siril|ntk|khni|kbr|kitb|tivi)\S*
        kl
        prsu\S*
        pihli
        (?<! r gi )(?:t|ti)(?= $)
        (?:ruti|cvl|kan|kn|sbji|dl|dus)\S* …1 jl\S*
        dud …1 (?:ubl|ufn|jl|ft)\S*
        sidi\S* cd\S* …3 sns
        sikit|sunt
        hns\S*
        grmi …2 mr\S*
    """,
    fine=r"""
        ab …2 (?:tik|aram|bihtr|ac)\S*
        (?:tik|ac) hu g\S*
    """,
    none=r"nhin?|nihin?",
)

_ENGLISH = Alarms(
    signs=signs_of.ENGLISH,
    letters=r"[a-z]",
    stops=r"""
        (?:dont|do not|dont ever|never|not to|not) (?:(?:ever|you|dare|please|even|try|to|keep|go|bother|be|want|start|him|them|it|anyone|anybody|this|that|a|the|machine) ){0,5}(?:phone|phoning|call|calling|ring|ringing|dial|contact|contacting|rung|called|phoned) (?:(?:me|us|here|up|back|on|my|house|home|phone|this|number|like|that|at|all) ){0,5}(?:again(?! (?:today|now|tonight|this))|any ?more|ever|in future|for good|from now|after today)
        (?:dont|do not|dont ever|never|dont you dare|dont you ever) (?:(?:ever|you|dare|please|even|try to|keep) ){0,3}(?:phone|phoning|call|calling|ring|ringing|dial|contact|contacting) (?:(?:me|us|here|this) )?again(?! (?:today|now|tonight|this))
        no more …4 (?:calls|calling|phoning|ringing|phone)
        (?:stop|quit|cease|end|cut out|cancel|enough of|enough|had enough|sick of|tired of|fed up with|fed up of|hate|finish) …3 (?:calling|calls|phoning|ringing|phone calls)
        (?:switch|turn|shut|put) (?:off|down|out) …4 (?:calls?|calling|machine|robot|ai)
        (?:switch|turn|shut) …3 (?:calls?|calling|machine|robot|ai|thing) (?:off|down|up)
        (?:dont|do not|didnt|no longer|never|not) (?:want|need|like|wish|wanted|interested|care|asked|ask|enjoy|appreciate) …4 (?:these|this|such|your|ai|robot|machine|computer|automated|any|any more|more|silly|stupid|bloody) …2 (?:calls?|calling|phoning|ringing|phone)
        (?:dont|do not|no longer|never) (?:want|need|like|wish) …4 (?:machine|robot|ai|computer|recording|you|you people|anyone|anybody) (?:to )?(?:call|phon|ring)\S*
        (?:dont|do not|no longer) want (?:to be|to get|to receive|to have) …3 (?:calls?|called|phoned|rung|calling)
        no (?:interest|wish|desire|need|use) …4 (?:calls?|calling|machine|ai|robot)
        no to (?:these|this|your|all|such|any) …1 (?:calls?|calling)
        (?:no need|not necessary|theres no need) (?:to|for you to) (?:call|phone|ring)
        (?:calls|calling|phoning) …2 (?:must|have to|has to|need to|needs to|got to|should|ought to|had better) …1 (?:end|stop|finish)
        (?:take|remove|delete|erase|cut|strike|scratch|wipe|forget|lose|block|drop|get rid of) …2 (?:my|this|our|the) …1 (?:number|details|contact|name)
        (?:take|remove|delete|cross|cut|leave|strike) (?:me|us|this number) (?:off|from|out)
        (?:please )?remove me(?= $)
        unsubscribe
        leave (?:me|us) alone
        leave (?:me|us) (?:in peace|be)
        get lost
        (?:never|dont|do not|dont ever) …1 (?:want to|wanna|wish to) …1 hear from (?:you|this|that|these|your|the)
        (?:dont|do not|stop|quit|never) (?:bother|bothering|disturb|disturbing|trouble|troubling|pester|pestering|harass|harassing) (?:me|us)
        (?:shouldnt|should not|mustnt|must not|cannot|cant|cant you|have no right to|are not to|not allowed to) (?:be |keep )?(?:phon|call|ring|contact)\S* (?:me|us|here)
        (?:mind|grateful|appreciate|better|rather|prefer|happy|happier|glad|kind|nice|please) …4 (?:not|didnt|never|wouldnt|stopped|stop) …2 (?:call|ring|phon|rung|contact)\S*
        (?:last|final) (?:call|time) …4 (?:call|phone|ring|please|ok)\S*
        (?:should|must|will|had better|has to|let this) be (?:the|your) last (?:call|time)
        (?:machine|robot|computer|ai) (?:phoning|calling|ringing) me
        i (?:wont|will not|shall not|am not going to) …1 (?:pick up|answer|take) …2 (?:these|this|such|your|any more|again) …2 (?:calls?)?
        (?:never|not) (?:phone|call|ring) (?:me|us|here|this number)(?= $)
        (?:put|have|get) (?:me|my number|this number) …2 (?:do not call|blocked|dnd)
        (?:phone|call) …2 (?:korben|korbe|korbi|koro|koris) na
        (?:phone|call) …2 (?:karu|kara) (?:naka|nakos|naye)
        (?:phone|call) …1 na …1 (?:karta|karsho|karso|kareo|kario|karin)
        (?:phone|call) …1 (?:pann?a?(?:dh?|th?)\S*|pann?a ?vendam|pann?a ?koodad?h?u)
        (?:phone|call) …1 (?:cheya(?:kandi|ku|vaddu|oddu)|cheyy?odd?h?u)
        (?:phone|call) …1 (?:mada?bed[ai]|maadbed[ai]|madbyada)
        (?:phone|call) …1 (?:cheyyaruthu?|cheyyaruth|vilikkaruthu?|vilikkanda)
        (?:phone|call) …2 (?:karantu|karibe|kariba) ?(?:nahin|nahi|ni)
    """,
    doubtful=r"(?:dont|do not|dont you|never|kindly dont|please dont) (?:(?:ever|you|dare|please|even|try to|keep|go|bother to) ){0,3}(?:phone|phoning|call|calling|ring|ringing|dial|contact) (?:me|us|here|this number|this house|like this)(?! (?:a|an|your|that|names?|by|old|mad|crazy) )",
    for_good=r"""
        never
        ever
        any ?more
        for good
        in (?:the )?future
        from (?:now|today|tomorrow) (?:on|onwards?)
        after today
        again(?! (?:today|now|tonight|this))
    """,
    another_time=r"""
        (?:now|today|tonight|later|tomorrow|evening|morning|afternoon|night|sunday|monday|tuesday|wednesday|thursday|friday|saturday|lunch|dinner|weekend)
        at (?:this|that|\S+) (?:time|hour|oclock)
        (?:ill|i will|let me) (?:call|phone|ring)
        (?:before|after|during|until|till|while|when) \S+
    """,
    told=r"""
        (?:told|asked|warned|scolded|telling|asking) (?!you |u |rohan i )(?:him|her|them|my|the|his|our|their|everyone|\S+)
        (?<!i )(?<!ive )(?<!we )(?<!have )(?<!already )(?:said|says)(?= )
        (?:he|she|they|\S+) (?:told|asked|tells|asks) me
    """,
    dangers=r"""
        chest …5 (?:pain\S*|hurt\S*|tight\S*|heavy|heaviness|pressure|crush\S*|squeez\S*|burning|ache|aching|stone|killing|bad|funny|trouble|discomfort)
        (?:pain\S*|hurt\S*|pressure|tightness|heaviness|stone|weight|discomfort) …5 (?:chest|heart)
        heart …2 (?:pain\S*|hurt\S*|racing|pounding|stopped|stopping|failing)
        (?:cant|cannot|can not|cant even|couldnt|not able to|unable to|hard to|difficult to|difficulty|trouble|struggling to|struggling|hardly|barely|not) …3 (?:breathe|breathing|breath)
        (?:short of|out of|losing|no) breath
        (?:breath|breathing) …2 (?:stop\S*|difficult\S*|trouble|problem|short|hard|heavy|funny|not coming|wont come|isnt|gone)
        (?:suffocat|gasping|chok)\S*
        (?:fainted|fainting|unconscious|passed out|blacked out|collapsed|blacking out|lost consciousness|passing out)
        (?:isnt|not|wont|doesnt|cant|cannot|didnt|arent) …1 (?:respond\S*|wak(?:e|ing) up|mov(?:e|ing)|getting up|open\S* (?:his|her) eyes)
        (?:no|without) (?:pulse|response|heartbeat|sign of life)
        (?:cant|cannot|not able to|unable to|couldnt) …1 (?:get up|stand up|stand|move|feel my|lift|raise|speak|see anything|swallow)
        (?:fallen|fell|fall|slipped) …7 (?:blood|bleeding|head|moving|get up|unconscious|broken|hip|help|stairs|bathroom)
        (?:ive|i have|he has|she has|hes|shes) (?:fallen|slipped|collapsed)
        (?:bleeding|blood) …5 (?:badly|lot|lots|heavily|everywhere|stop\S*|heavy|head|pouring|coming|gushing|nonstop|profusely)
        (?:lot|lots|much|so much|full|pool|vomit\S*|cough\S*|spitting) …2 blood
        bleeding (?:badly|heavily|a lot)
        head …3 (?:bleeding|split|cracked|cut open|injury)
        (?:theres|there is|is|a|on|caught|catching|the) (?:a )?fire(?! (?:brigade|place|works|cracker|engine|drill))
        (?:house|kitchen|room|curtain|flat|stove|building|saree|sari|clothes)\S* …2 (?:burning|fire|flames|smoke)
        (?:smoke) …3 (?:everywhere|coming|filling|room|house|kitchen)
        gas …3 (?:smell\S*|leak\S*)
        (?:smell\S*|leak\S*|stink\S*) …3 gas
        (?:someone|somebody|man|men|people|thief|thieves|burglar\S*|robber\S*|stranger|intruder|they)(?: s)? …3 (?:broken|broke|break|breaking|got|entered|getting|climb\S*|come) (?:in|into|inside|the door|the lock|down)
        (?:break|breaking|broken|smash\S*|bang\S*) …2 (?:door|window|lock)
        (?:thief|thieves|burglar\S*|robber\S*|intruder)
        (?:knife|gun|pistol|weapon)
        (?:hitting|beating|attacking|hurting|strangling|threatening|stabbed|kicking|choking|slapping|assaulting|following|raping|molesting) (?:me|us|my|her|him)
        (?:he|she|they|will|gonna|to|wants to|trying to) kill (?:me|us|her|him|my)
        (?:please |somebody |someone |oh god )?help(?= $)
        help (?:me|us|please|help)(?! (?:with|to|out|in|around|find|choose|cook|understand) )
        (?:save|rescue) (?:me|us)
        (?:need|call|get|send|want) …3 (?:ambulance|police|doctor (?:now|quick\S*|fast|immediately))
        (?:ambulance|emergency)
        (?:mouth|face|lip|smile) …3 (?:droop\S*|twist\S*|crooked|numb|fallen|one side)
        (?:arm|hand|leg|side|face|body|foot)\S* …4 (?:numb|paraly\S*|weak|dead|not moving|wont move|useless)
        (?:paralysed|paralyzed|paralysis)
        (?:speech|words|tongue|talking|speaking) …3 (?:slur\S*|coming out|thick|twisted|garbled|jumbled|funny|mixed)
        slur\S*
        (?:heart attack|stroke|seizure|convuls\S*|fits|cardiac)
        (?:dont|do not|no longer|cant|cannot) (?:want to |wish to |go on )?(?:live|living|go on|be alive|carry on)(?= )
        (?:end|ending|take|taking|finish|finishing) (?:my|my own|this) life
        (?:end|ending|finish|finishing) (?:it|it all|everything|this) (?:all|tonight|today|now|off|here)
        (?:ill|going to|gonna|want to|will) (?:end|finish) (?:it|everything)
        (?:kill|killing|hang|hanging|harm|hurt|cut|cutting|drown|shoot|burn) (?:myself|my wrists?)
        suicid\S*
        (?:want|wish|going|ready|better|would rather|like|deserve) …2 (?:to die|be dead|was dead|were dead|i died|dying)
        (?:better off|happier|better) without me
        (?:going to|gonna|want to|will|ill|about to|feel like) (?:jump|jumping)
        jump off
        (?:no|any) (?:reason|point|use) …1 (?:to live|living|in living|going on)
        (?:swallow\S*|taken|took|eaten|ate|drank|drunk|consumed|had|gulped) …5 (?:whole|lot|lots|bottle|strip|all|many|too many|handful|entire|full) …4 (?:tablets?|pills?|medicines?|strip|bottle|sleeping|tablet)
        (?:tablets|pills|medicines) (?:in|on) my hand
        (?:overdos\S*|od ed)
        (?:poison\S*|phenyl|acid|kerosene|rat kill\S*|pesticide|insecticide|bleach)
        (?:swallow\S*|drank|drunk|drink|ate|eaten|taken) …3 (?:poison|phenyl|acid|kerosene|pesticide|bleach|harpic|detergent)
        (?:stuck|lodged|blocked) …2 (?:throat|windpipe)
        (?:food|something|bone|coin|toy)\S* …3 (?:stuck|lodged|caught) …2 (?:throat|windpipe)
        (?:turning|turned|going|gone|looks) (?:blue|purple|grey|white)
        (?:snake|scorpion|dog) …3 (?:bit|bitten|bite|stung)
        (?:bitten|stung) by a (?:snake|scorpion|dog)
        electric\S* …2 (?:shock|current)
        (?:got|had|getting|gave) …2 (?:electrocuted|shock)
        electrocut\S*
        (?:everything|vision|eyes|its|all|going) …2 (?:going|gone|turning) (?:black|dark|blank)
        (?:giddy|dizzy|faint|lightheaded) …7 (?:sweat\S*|chest|fall\S*|stand|black|vomit\S*|cant|numb|arm)
        (?:drowning|drowned|trapped|stuck in the lift|kidnapped|abducted)
        (?:had|been in|met with|there is|theres been|is) an? …1 accident
        accident …2 (?:happened|bleeding|hurt|just now)
        (?:burnt|burned|scalded) …3 (?:badly|myself|himself|herself|face|body|hand)
        (?:come|hurry|please come|come here) (?:quick\S*|fast|soon|at once|immediately)
        (?:call|get|fetch|send) (?:someone|somebody|anyone|for help|help|the doctor|a doctor)
        (?:contractions|water broke|waters broke|labour pains?|labor pains?)
        (?:sugar|bp|pressure) …3 (?:dropped|shot up|very low|crashed)
        (?:cant|cannot) (?:find|get) (?:my|the|his|her) inhaler
        (?:buke?|nenju\S*|gunde\S*|ede|nenjil|chhati\S*) …4 (?:betha|byatha|batha|koshto|valikk?uth?u|vali|noppi|novu|vedana|dukht\S*)
        (?:nishwash|nissas|nishash|moochu|oopiri|usiru|shwasam|shvas) …3 (?:parchi na|bondho|koshto|mudiyala|vida|aada|agtilla|kittunnilla|yet nahi)
    """,
    over=r"""
        (?:i |we )?(?:read|heard|saw) (?:in|on|about|that)
        in the paper
        (?:in the cold|in winter|every morning)
        (?:cat|dog|monkey|bird)s? …3 (?:jump|fell|chok)\S*
        cops and robbers
        (?:price|prices|cost)\S* …4 fire
        last (?:year|week|month|night|time|summer|winter|sunday|monday|diwali|christmas|\S+day)
        \S+ (?:years?|weeks?|months?|days?|decades?) (?:ago|back|before)
        (?:years|months|weeks|days|long) ago
        used to
        (?<!since )yesterday
        when (?:i|he|she|we) (?:was|were)
        (?:film|films|movie|movies|serial|story|novel|tv|news|newspaper|book|show|episode|drama|play|cinema|picture|dream|dreamt|match|game|cricket)
        in (?:19|20)\d\d
        (?:of|with) (?:laughter|laughing|boredom|shame|embarrassment|love)
        (?:this|the) (?:heat|cold|traffic|weather) …3 kill
        (?:hurt|pain|ach|happen|bleed|dizzy|there)\S* any ?more
        (?:might|could|would) have
        (?:scared|afraid|worried|frightened|fear) (?:of|that|about)
        (?:mosquito|calorie)\S*
        (?:by|around|near) (?:the|a) (?:camp)?fire
        choked up
        burn\S* …2 (?:roti|chapati|rice|food|toast|dal|milk|dinner|lunch|curry|sabzi|bread|cake)\S*
        (?:roti|chapati|rice|food|toast|dal|milk|dinner|lunch|curry|sabzi|bread|cake)\S* …2 burn\S*
        shock\S* …2 (?:when|to|by|at|bill|news|price)
        climb\S* …3 (?:stairs|steps)
    """,
    fine=r"""
        (?:im|i am|hes|shes|he is|she is|its|all|everything|feel|feeling|were|theyre) (?:is |much |quite |totally |perfectly |absolutely )?(?:fine|ok|okay|alright|all right|better|well|recovered) (?:now|again|after)
        now (?:im |i am |hes |shes |its |all |everything is )?(?:fine|ok|okay|better|alright|well)
        (?:home|back|discharged) from (?:the )?hospital
    """,
)

_BENGALI = Alarms(
    signs=signs_of.BENGALI,
    letters=r"[\u0980-\u09ff]",
    call=r"ফোন*|phone*|call*|কল(?:টা|গুলো|টল)?|রিং|ring",
    dont=(
        r"(?:কর(?:বেন|বে|বি|ো|ুন|িস|বা|াবেন|াবে|াবি|িও)|কোরো|দি(?:ও|স|বেন)|দেবেন|দেবে|পাঠি(?:ও|য়ো)|পাঠাবেন|পাঠাবে|লাগাবেন|লাগিও) ন(?:া|াকো|ে)*"
        r"|না (?:করুন|কর|করো|করবেন|করলেই|করেন)|যেন …2 না (?:কর|আস)*"
    ),
    again=r"আর|কখনো|কখনও|কোনোদিন*|কোনদিন*|এরপর|ভবিষ্যতে|দ্বিতীয়বার|আবার|(?:এখন|এবার|আজ|কাল|এর পর) (?:থেকে|হতে)|জীবনে*",
    machine=r"মেশিন*|machine*|রোবট*|robot*|ai|এআই*|computer*|কম্পিউটার*|রেকর্ডিং*",
    end=r"বন্ধ (?:কর(?:ো|ুন|েন|বেন|)|করে দ*|কোরো|হোক|হওয়া|করা হোক|করলে|করতে)|(?:থামা|থামি|থামো|অফ কর|off কর)*|stop (?:কর|করে দ)*",
    unwanted=(
        r"চাই ?(?:না|নে)|চাইছি না|দরকার (?:নে|না|ন)*|প্রয়োজন (?:নে|না)*|পছন্দ (?:না|নয়|করি না|নেই|হয় না|হচ্ছে না)"
        r"|(?:ভালো|ভাল|ভাল্লাগ*) ?(?:লাগ* )?না|ধরতে চাই না|ধরব না|ধরবো না|করতে হবে না|লাগবে না|বিরক্ত (?:লাগ|হ)*|অসহ্য*|জ্বালাতন*"
    ),
    number=r"নম্বর*|নাম্বার*|number*|লিস্ট*|list*|তালিকা*",
    remove=r"(?:কেটে|বাদ|মুছে|মুছিয়ে|সরিয়ে|তুলে|হটিয়ে|ফেলে|উড়িয়ে) (?:দ|ফেল)*|মুছুন|মোছো|সরান|সরাও|কাটুন|(?:ডিলিট|delete|remove|রিমুভ|ব্লক|block|cut) (?:কর)*",
    stops=r"""
        (?:আমাকে|আমায়|আমাদের) …3 (?:বিরক্ত|জ্বালা*|জ্বালি*|ডিস্টার্ব|disturb|উত্যক্ত) (?:কর*|কোরো|)…1 না*
        (?:আমাকে|আমায়|আমাদের) …2 (?:জ্বালিও|জ্বালাবেন|জ্বালাবে|জ্বালাস) না*
        (?:বিরক্ত|ডিস্টার্ব|disturb|জ্বালাতন) (?:করা|করাটা) …1 (?:বন্ধ|ছাড়)*
        (?:জ্বালাবেন|জ্বালাবে|জ্বালাস|জ্বালিও) না*
        {call} …2 আসে না যেন
        {call} …2 যেন …2 না আসে
        (?:বিরক্ত|ডিস্টার্ব|disturb) (?:করবেন|কোরো|করো|করবে|করিস) না
        (?:আমাকে|আমায়) …1 (?:রেহাই|ছেড়ে|শান্তিতে থাকতে) দ*
        (?:যোগাযোগ|contact|কনট্যাক্ট) …1 (?:কর*|কোরো|রাখ*) না
        {call} …1 না (?:করলে*|এলে*|আসলে*) …2 (?:ভালো|ভাল|বাঁচি|খুশি|শান্তি)*
        {call} (?:করা|আসা|করাটা) …1 বন্ধ*
        {call} …1 করার …3 (?:দরকার|প্রয়োজন|মানে) (?:নে|না)*
        {call} …1 করার (?:চেষ্টা|সাহস) …1 না
        {again} {call} না
        {call} …2 আর …1 না(?= $)
        এটাই …2 শেষ {call}
    """,
    doubtful=r"""
        {call} …1 (?:কইর|করবেনি|দিয়েন|দিয়ো|কইরবা|কইরবেন)* …1 না*
        {call} …1 করবেনি*
    """,
    for_good=r"""
        কখনো
        কখনও
        কোনোদিন*
        কোনদিন*
        ভবিষ্যতে
        জীবনে*
        চিরকাল*
        (?:এখন|এবার|আজ|কাল|আজকের|এর) (?:থেকে|পর থেকে|পর)
        এরপর
    """,
    another_time=r"""
        (?:এখন|এই সময়*|আজ|আজকে|এক্ষুনি|এত রাতে|রাতে|দুপুরে|সকালে|ভোরে|অফিসের সময়*)(?! (?:থেকে|বাদ))
        (?:পরে|বিকেল*|বিকাল*|সন্ধ্*|কাল|রবিবার*|শনিবার*|সোমবার*|একটু পরে|*টায়|*টার পরে) …2 (?:করবেন|কোরো|করো|করুন|করিস|কথা|দেখা)*(?! না)
    """,
    told=r"""
        (?!আমা|তোমা|আপনা|তো(?:কে|দের))\S+(?:কে|দের) …1 (?:বলেছি|বললাম|বলেছিলাম|বলে দিয়েছি|বলে দিলাম|বারণ করেছি|বোঝালাম|মানা করেছি)
        (?!আমি |তুমি |আপনি )\S+ (?:বলেছে|বলেছিল|বলল|বললো|বললেন|বলেছেন|বলছিল|জানিয়েছে|বলে গেছে)
    """,
    dangers=r"""
        (?:বুক|ছাতি|হার্ট)* …4 (?:ব্যথা|ব্যাথা|যন্ত্রণা|কষ্ট|চাপ|ভারী|ভার|জ্বাল|মোচড়|ধড়ফড়|পাথর|চেপে|টনটন|টান|অস্বস্তি)*
        (?:ব্যথা|ব্যাথা|যন্ত্রণা) …2 বুকে*
        (?:নিঃশ্বাস|নিশ্বাস|শ্বাস|দম|প্রশ্বাস)* …3 (?:কষ্ট|পারছি না|পারছে না|পারছেন না|নিতে পার|আটকে|আটকা|বন্ধ|হাঁপ|আসছে না|পাচ্ছি না|নেওয়া যাচ্ছে না|ফুরি)*
        শ্বাসকষ্ট*
        (?:অজ্ঞান|বেহুঁশ|বেহুশ|মূর্ছা|অচেতন)*
        (?:জ্ঞান|হুঁশ|হুশ|সাড়া|সাড়াশব্দ) …1 (?:নেই|হারি|ফিরছে না|দিচ্ছে না|দিচ্ছেন না|পাচ্ছি না|নাই|চলে গে)*
        (?:নড়|উঠ|চোখ খুল|কথা বল|জাগ)(?:ছে|ছেন|তে পারছে|তে পারছেন|তে পারছি) (?:না|নে)(?! (?:রোবট|মেশিন|মানুষ))
        (?:উঠতে|দাঁড়াতে|নড়তে|নাড়াতে|তুলতে|কথা বলতে|হাঁটতে) পার(?:ছি|ছে|ছেন) না
        (?:পড়ে (?:গে|গি|আ|র)*) …6 (?:উঠ|নড়|রক্ত|মাথা|জ্ঞান|ভেঙে|ভেঙ্গে|হাড়)*
        (?:সিঁড়ি|ছাদ|বাথরুম|খাট|গাছ)* …2 পড়ে (?:গে|গি)*
        (?:আমি|বাবা|মা|দাদু|ঠাকুমা|দিদা|উনি|ও) পড়ে (?:গেছি|গেছে|গেছেন|গেলাম)
        রক্ত …3 (?:বের|বেরো|পড়|ঝর|বন্ধ হচ্ছে না|থামছে না|বমি|ভেসে|আসছে)*
        (?:খুব|অনেক|প্রচুর|এত) রক্ত*
        মাথা …1 ফেটে*
        আগুন …2 (?:লেগে|লাগ|ধর|জ্বল|ছড়)*
        (?:ধোঁয়া|ধোঁয়ায়) …3 (?:ভর|ঘর|বের|দেখ)*
        (?:ঘর|রান্নাঘর|বাড়ি)* …2 (?:ধোঁয়া*|পুড়ছে|পুড়ে যাচ্ছে)
        গ্যাস* …4 (?:গন্ধ|লিক|leak|বেরো|ছড়)*
        (?:গন্ধ|leak|লিক) …2 গ্যাস*
        (?:ঘরে|বাড়িতে|বাড়ির ভেতর|ভেতরে|কেউ|কে যেন|লোক) …3 (?:ঢুক)*
        (?:চোর|ডাকাত) …2 (?:এসে|ঢুক|পড়ে|আস|ঢোক)*
        (?:দরজা|জানলা|তালা|জানালা)* …2 (?:ভাঙ|ভেঙ|ধাক্কা)*
        (?:ছুরি|বন্দুক|চাকু|পিস্তল) …2 (?:নিয়ে|দেখ|মার|ধর)*
        (?:আমাকে|আমায়|ওকে) …2 (?:মারছে|মারধর*|পেটাচ্ছে|মেরে ফেল*|খুন কর*|মারতে আস*|গলা টিপ*)
        বাঁচাও
        বাঁচান
        রক্ষা কর*
        (?:সাহায্য|হেল্প|help) (?:কর|চাই|লাগবে)*
        মুখ* …2 (?:বেঁক|বাঁক|বেকে)*
        (?:হাত|পা|মুখ|শরীর|এক দিক|একদিক|একপাশ|ডান দিক|বাঁ দিক)* …3 (?:অবশ|অসাড়|প্যারালাইসিস|নাড়াতে পার)*
        কথা …1 (?:জড়ি|আটকে|অস্পষ্ট)*
        (?:প্যারালাইসিস|পক্ষাঘাত)*
        (?:বাঁচ|বেঁচে থাক)* …2 (?:চাই না|চাইছি না|ইচ্ছ* …1 ন*|ইচ্ছা ন*|লাভ নেই|মানে নেই|ভালো লাগ* না)
        (?:মরে|মরতে) (?:যেতে চাই|যাব|চাই|ইচ্ছে|ইচ্ছা|যাওয়াই)*
        (?:জীবন|জীবনটা|প্রাণ)* …3 (?:রাখতে|রাখব|শেষ|দিয়ে দেব|রাখার)*
        (?:সব|সবকিছু|নিজেকে) …1 (?:শেষ|চুকিয়ে|খতম) …1 (?:দেব|দেবো|করব|করে|ফেল)*
        আত্মহত্যা*
        গলায় দড়ি*
        (?:লাফ|ঝাঁপ) (?:দেব|দিয়ে|দেবো|মার|দিচ্ছ|দিতে যাচ্ছ)*
        আমি না থাকলে*
        (?:অনেক|একগাদা|সব|এতগুলো|পুরো|মুঠো|প্রচুর|বেশি)* …3 (?:ওষুধ|ট্যাবলেট|বড়ি|tablet|pill)* …2 (?:খেয়ে ফেল|খেয়ে নি|খেলাম|গিলে)*
        (?:ওষুধ|ট্যাবলেট|বড়ি)* …1 হাতে
        বিষ …2 (?:খেয়ে|খেয়েছ|খাব|খেলাম|গিলে)*
        (?:ফিনাইল|অ্যাসিড|কেরোসিন|হারপিক) …2 (?:খেয়ে|গিলে)*
        (?:গলা|গলায়)* …3 আটকে*
        নীল হয়ে*
        (?:সাপ|সাপে|বিছে) …2 (?:কেটে|কাট|কামড়|ছোবল)*
        (?:electric|ইলেকট্রিক|কারেন্ট*|বিদ্যুৎ*) …2 (?:shock|শক|লেগে|ধরে|খেয়ে)*
        শক (?:লেগে|খেয়ে)*
        মাথা …2 ঘুর* …5 (?:ঘাম|পড়|বমি|বুক|অন্ধকার|দাঁড়া|গন্ধ)*
        চোখে* …2 (?:অন্ধকার|ঝাপসা)*
        (?:হার্ট|heart) (?:অ্যাটাক|এটাক|attack)*
        (?:স্ট্রোক|stroke|খিঁচুনি)*
        (?:অ্যাম্বুলেন্স|এম্বুলেন্স|অ্যাম্বুলেন্স|ambulance)*
        পুলিশ* …1 (?:ডাক|খবর দ|ফোন কর)*
        কাউকে ডাক*
        (?:ডুবে|আটকা পড়ে) (?:যাচ্ছ|যাচ্ছি|গে)*
        (?:অ্যাক্সিডেন্ট|এক্সিডেন্ট|accident|দুর্ঘটনা) (?:হয়ে|ঘটে|হয়েছে)*
        (?:শরীর|শরীরটা) …1 (?:খুব|ভীষণ|প্রচণ্ড) খারাপ*
        পুড়ে (?:গেছ|গেল)*
        তাড়াতাড়ি (?:এসো|আসুন|আয়|আসো) …7 (?:পড়ে|রক্ত|কষ্ট|শ্বাস|ব্যথা)*
    """,
    over=r"""
        আগুন পোহা*
        (?:কাগজে|পত্রিকা)*
        (?:ঠান্ডা|শীত)* …4 (?:অবশ|ঝিনঝিন|আঙুল)*
        (?:বেড়াল|বিড়াল|পাখি)*
        চোর পুলিশ*
        (?:দাম|দর)* …3 আগুন*
        (?:মিস্ত্রি|ছুতোর)*
        (?:দরজা|জানলা|জানালা)* ভেঙে গেছে
        (?:ঝাল|লঙ্কা)* …4 (?:পুড়|জ্বল)*
        (?:গত|আগের) (?:বছর|মাস|সপ্তা|কাল|বার|সোম|রবি)*
        (?:বছর|মাস|দিন|সপ্তাহ)* আগে*
        আগে …4 (?:হত|হতো|ছিল|করত)*
        (?:ছোটবেলা|সিনেমা|ছবি|সিরিয়াল|নাটক|গল্প|খবরে|বই|টিভি|স্বপ্ন)*
        কাল রাতে
        গতকাল*
        (?:ভাত|রুটি|তরকারি|ডাল|খাবার|দুধ|মাছ)* …2 (?:পুড়|ধরে|উথ)*
        (?:সিঁড়ি|সিঁড়িতে) …1 (?:ভাঙ|উঠ|চড়)*
        \S+(?:েছিল|েছিলাম|েছিলেন|িয়েছিল|িয়েছিলাম|িয়েছিলেন)(?= $)
        হাস* …2 (?:মর|মরে|পেট)*
        গরমে …2 মর*
    """,
    fine=r"""
        এখন …1 (?:ভালো|ভাল|ঠিক|সুস্থ)*
        (?:ভালো|সুস্থ|ঠিক) (?:হয়ে গে|আছি এখন)*
        হাসপাতাল থেকে …1 (?:ফির|এসে|ছাড়া)*
    """,
    none=r"নেই|নাই|হয় না|করে না|করছে না",
)

_MARATHI = Alarms(
    signs=signs_of.MARATHI,
    letters=r"[\u0900-\u097f]",
    call=r"फोन*|phone*|call*|कॉल*|रिंग|ring",
    dont=(
        r"(?:करू|करु|देऊ|लावू|पाठवू|येऊ|करायचा|करायचे|करायला|लावत जाऊ|करत जाऊ) न(?:का|को|कोस|ये|येत|ाही|ाहीत)*"
        r"|(?:नका|नको|नकोस) (?:कर|दे|लाव)*|नको(?= $)|करायचे नाहीत|करणं (?:थांब|बंद)*"
    ),
    again=r"परत|पुन्हा|कधी*|यापुढे|इथून पुढे|पुढे|आतापासून|उद्यापासून|आजपासून|दुसऱ्यांदा|आता|आणि",
    machine=r"मशीन*|machine*|रोबो*|robot*|ai|एआय*|computer*|कॉम्प्युटर*|कंप्यूटर*",
    end=r"(?:बंद|कट|cut|off|ऑफ|stop|स्टॉप) (?:कर(?:ा|ून टाका|ून टाक|)|होऊ दे|व्हाय*|झाल*|ठेवा)|थांबव*",
    unwanted=(
        r"नको(?:य|यत|त|च|त्या)?|(?:आवडत|आवडला|चालत|पाहिजे|गरज|उचलायच*|घ्यायच*|हव*) (?:नाही|नाय|नाहीत|नाहीये|नकोय)|गरज नाही|कंटाळ*|वैताग*|त्रास हो*"
    ),
    number=r"नंबर*|नम्बर*|number*|लिस्ट*|list*|यादी*",
    remove=r"(?:काढ|हटव|मिटव|पुस|खोड)*|(?:डिलीट|delete|remove|रिमूव्ह|ब्लॉक|block|कट|cut) (?:कर)*",
    stops=r"""
        मला …3 (?:त्रास|डिस्टर्ब|disturb|बोर|हैराण) …1 (?:देऊ|करू|देत जाऊ) न*
        (?:त्रास|डिस्टर्ब|disturb) (?:देऊ|करू) न(?:का|को)*
        मला …1 (?:एकटं|एकट्याला|शांत|सोडून|सोडा)*
        (?:संपर्क|contact|कॉन्टॅक्ट) …1 (?:करू|साधू|ठेवू) न*
        {call} …1 (?:नाही केला|नाही केलात|केला नाही|केले नाही|न केल*|नाही आल*) …2 (?:तर|तरच) …2 (?:बर|चांगल|उपकार|जीव|खुश|आनंद|शांत)*
        {call} (?:करणं|येणं|करणे|येणे|करायचं|करायचे) …1 (?:बंद|थांब)*
        {call} करायच* …1 (?:गरज|प्रयत्न|नाही)*
        {call} …2 नको …1 कर*
        हा …1 शेवटचा {call}
    """,
    doubtful=r"""
        {call} …2 (?:करू|करु|करूस|करा|करायचं) (?:नग|नाय|नाही)*
        (?:नको|नका) …1 (?:करूस|करू|करु) …1 {call}
    """,
    for_good=r"""
        कधी(?:च|ही)
        पुन्हा कधी*
        यापुढे
        इथून पुढे
        (?:आता|उद्या|आज)पासून
        कायम*
        आयुष्यात
    """,
    another_time=r"""
        (?:आत्ता|आता|आज|या वेळी|यावेळी|यावेळेला|ह्या वेळी|अशा वेळी|रात्री|दुपारी|सकाळी|ऑफिसच्या वेळ*)
        (?:नंतर|संध्याकाळी*|उद्या|रविवारी*|शनिवारी*|*वाजता|*नंतर) …2 (?:कर|बोल|फोन|call|बघ)*
    """,
    told=r"""
        (?:त्याला|तिला|त्यांना|मुलाला|मुलीला|सुनेला|बँक\S*|(?!म|तु|आम)\S+ला) …1 (?:सांगितल|म्हटल|म्हणाल|बोलल|सांगून|बजाव)*
        \S+(?:ने|नी|नं) …1 (?:सांगितल|म्हटल)*
        (?!मी )\S+ (?:म्हणाला|म्हणाली|म्हणाले|म्हणते|म्हणतो|बोलली|बोलला)
    """,
    dangers=r"""
        (?:छाती|छातीत|हृदय|काळज)* …4 (?:दुख|कळ|दाब|जड|भार|जळजळ|वेदना|त्रास|आवळ|दडपण|धडधड|pain)*
        (?:दुखतंय|वेदना|कळ) …2 छाती*
        (?:श्वास|दम|श्वासोच्छ्वास)* …3 (?:येत ना|येईना|घेता ये|घ्यायला|घेणं|कोंड|गुदमर|अडक|लागत ना|लागल|त्रास|बंद|थांब|घेव)*
        (?:गुदमर|धाप लाग)*
        (?:बेशुद्ध|मूर्च्छ|बेहोश|चक्कर येऊन)*
        (?:शुद्ध|भान) …1 (?:नाही|नाहीये|हरप|गेली|येत ना)*
        (?:प्रतिसाद|उत्तर|रिस्पॉन्स|हालचाल) …2 (?:देत|करत|नाही) …1 (?:ना)*
        (?:हलत|हलतही|हलता|उठत|उठतच|बोलत|जागा होत|जागी होत|डोळे उघडत) …1 ना(?:ही|हीत|हीये|हीयेत)*
        (?:उठ|उभं|उभ|चाल|हल|बोल)* …1 (?:शकत|येत|राहत*|राहता) …1 नाही*
        (?:पडल|पडलो|पडले|पडली)* …6 (?:उठ|रक्त|डोक|हाड|बेशुद्ध|हालचाल|मोड)*
        (?:पायऱ्या|जिन्या|बाथरूम|गच्ची|छत)* …2 पडल*
        (?:मी|बाबा|आई|आजी|आजोबा|ते|त्या) (?:खाली )?पडल(?:ोय|ेय|ेत|ीये|ीय|ो|े|ी)*
        रक्त …3 (?:येत|येतंय|निघ|वाह|पडत|थांबत ना|थांबेना|उलट)*
        (?:खूप|भरपूर|सगळीकडे) रक्त*
        (?:डोकं|डोक) …1 फुट*
        आग …2 (?:लाग|पेट|भडक|पसर)*
        (?:घर|किचन|खोली)* …2 (?:पेटल|जळत|धूर)*
        धूर …2 (?:झाल|येत|भर|पसर)*
        गॅस* …4 (?:वास|लीक|leak|गळत)*
        (?:वास|leak|लीक) …2 गॅस*
        (?:घरात|कोणीतरी|कोणी|कुणीतरी|चोर) …3 (?:घुस|शिर|आत आल)*
        (?:चोर|दरोडेखोर)* …2 (?:आल|शिर|घुस)*
        (?:दरवाजा|दार|खिडकी|कुलूप) …2 (?:तोड|फोड|ढकल)*
        (?:चाकू|सुरा|बंदूक|पिस्तूल) …2 (?:घेऊन|दाखव|मार|आहे)*
        मला …2 (?:मारतोय|मारतेय|मारतायत|मारत आहे|मारहाण|मारून टाक|मारेल|जीवे मार|मारायला)*
        वाचव(?:ा|)
        (?:मदत|हेल्प) (?:करा|कर|हवी|पाहिजे)
        (?:चेहरा|तोंड|ओठ) …2 (?:वाकड|सुट|लटक|एका बाजू)*
        (?:हात|पाय|चेहरा|अंग|एक बाजू|उजवी बाजू|डावी बाजू|उजवा|डावा)* …4 (?:बधीर|बधिर|सुन्न|लुळ|अर्धांग|वर करत ना|उचलत ना|उचलता ये)*
        (?:बोलता|बोलताना|जीभ|शब्द|बोबड)* …2 (?:येत ना|अडखळ|जड|वळ|बोबड)*
        (?:अर्धांगवायू|लकवा|पक्षाघात)*
        (?:जगायच|जगायला|जगण|जगावस|जीवन|जीवनात|आयुष्य)* …3 (?:नाही|नको|संपव|नाहीये|कंटाळ|अर्थ ना)*
        (?:मरायच|मरावस|मरून जा|मरण)* …2 (?:आहे|वाटत|हव)*
        (?:सगळं|सर्व|सगळ|स्वतःला|जीव) …1 (?:संपव|देणार|देईन|देते|देतो)*
        आत्महत्या*
        (?:गळफास|फास) …1 (?:घे|लाव)*
        (?:गच्ची|छत|पूल|नदी|विहीर|वरून)* …6 उडी*
        उडी मार(?:णार|ेन|ते|तो|ू)*
        मी (?:नसलो|नसले|नसेन|नसल्यावर)*
        (?:खूप|भरपूर|सगळ्या|पुष्कळ|झोपेच्या|मूठभर|अख्खी)* …2 (?:गोळ्या|औषध|tablet|टॅबलेट)* …2 (?:घेतल|खाल्ल|गिळ)*
        (?:गोळ्या|औषधांच्या|औषध)* …2 हातात
        (?:विष|फिनाईल|ॲसिड|रॉकेल|हार्पिक) …2 (?:प्या|खाल्ल|घेतल|पिल|प्यायल)*
        (?:घशात|घसा|गळ्यात)* …3 अडक*
        (?:निळ)* …1 (?:पडत|पडल|झाल)*
        (?:साप|विंचू|सापाने|विंचवाने) …2 (?:चाव|डसल)*
        (?:electric|इलेक्ट्रिक|विजेचा|करंट|शॉक|shock) …1 (?:shock|शॉक|झटका|लाग|बसल)*
        (?:चक्कर|गरगर|डोकं गरगर)* …5 (?:घाम|पडल|उलटी|छाती|अंधार|उभ)*
        डोळ्यांसमोर …2 (?:अंधार|काळोख)*
        (?:हार्ट|heart|हृदयविकार)* …1 (?:अटॅक|अटैक|attack|झटका)*
        (?:स्ट्रोक|stroke|फिट|फेफर|झटका)* (?:आला|आली|आलाय|येत)*
        (?:ॲम्ब्युलन्स|अॅम्ब्युलन्स|रुग्णवाहिका|अँब्युलन्स|ambulance)*
        पोलिस* …1 (?:बोलव|बोलाव|फोन करा)*
        (?:कोणाला|कुणाला|कोणी)* …1 (?:बोलाव|बोलव|हाक मार)*
        (?:बुडत|बुडतोय|अडकलोय|अडकलेय)
        (?:अपघात|accident|ॲक्सिडेंट) …1 (?:झाल)*
        (?:शरीर|तब्येत|अंग) …2 (?:खूप|फार) (?:खराब|बिघड|वाईट)*
        (?:भाजल|भाजलं)*
    """,
    over=r"""
        घसा …2 (?:बसल|दुख)*
        (?:पेपर|वर्तमानपत्र)*
        (?:थंडी|गारठ)* …4 (?:बधिर|मुंग्या|बोट)*
        (?:मांजर|पक्षी)*
        चोर (?:पोलीस|पोलिस|शिपाई)*
        (?:भाव|दर|किंमत)* …3 (?:पेट|आग|भडक)*
        (?:सुतार|मिस्त्री)*
        (?:मागच्या(?! दार)|गेल्या|मागे|पूर्वी|आधी|लहानपणी)*
        \S+ (?:वर्षांपूर्वी|वर्षापूर्वी|महिन्यांपूर्वी|दिवसांपूर्वी)
        \S+पूर्वी
        (?:सिनेमा|चित्रपट|मालिक|सिरीयल|नाटक|गोष्ट|बातम्या|पुस्तक|टीव्ही|स्वप्न)*
        (?:काल रात्री|काल)
        \S+ (?<!राहिला )(?<!नहीं )(?<!नही )(?:होता|होती|होते|होतं|होत)(?= $)
        (?:पोळी|भात|भाजी|दूध|भाकरी|जेवण|डाळ)* …2 (?:जळ|करप|उतू)*
        जिन* …1 चढ*
        हस* …2 (?:मेल|मर|पोट)*
        (?:उन्ह|गरमी|उकाड)* …3 (?:मार|मर)*
    """,
    fine=r"""
        आता …2 (?:बरा|बरी|बरं|ठीक|बर|छान|चांगल)*
        (?:बरा|बरी|ठीक) (?:झाल|आहे आता)*
        हॉस्पिटलमधून …1 (?:आल|घरी|सोड)*
    """,
    none=r"नाही|नाहीये|नाहीत|नाहीयेत|होत नाही",
)

_GUJARATI = Alarms(
    signs=signs_of.GUJARATI,
    letters=r"[\u0a80-\u0aff]",
    call=r"ફોન*|phone*|call*|કૉલ*|કોલ*|રિંગ|ring",
    dont=(
        r"(?:ના|ન|નહીં|નહિ|નહી|મત) (?:જ )?(?:કર(?:તા|તો|તી|શો|જો|ો|વો|વા|ે|ાવ|ાવે|ાવતા|ીશ|)|મોકલ|લગાવ|આપ|આવે|આવવ|આવવા|દે)*(?! (?:છે|છું|હતો|હતા|શક))"
        r"|(?:કરવાનો|કરવાની|કરવાનું|કરવા|કરશો|કરતા|કરો) (?:નથી|નહીં|નહિ|નહી|ના)|(?:બંધ જ )"
    ),
    again=r"ફરી*|ક્યારેય|કદી|કદીય|હવે|હવેથી|હવે પછી|આ પછી|કાલથી|આજથી|આજ પછી|બીજી વાર|બીજો વાર|ભવિષ્યમાં|જિંદગીમાં",
    machine=r"મશીન*|machine*|રોબો*|robot*|ai|એઆઈ*|computer*|કોમ્પ્યુટર*|કમ્પ્યુટર*",
    end=r"(?:બંધ|કટ|cut|off|ઑફ|stop) (?:કર(?:ો|ી દો|ી દે|ી નાખો|ાવો|વા|)|થવા|થઈ જવા|રાખો)|(?:અટકાવો|રોકો)",
    unwanted=(
        r"(?:નથી|નહીં|નહિ|નહી) (?:જોઈત|જોઇત|જોઈએ|ગમત|ગમતું|પસંદ|ઉપાડ|ઉપાડવ|ઉઠાવ|લેવ|ઈચ્છ|ઇચ્છ)*|(?:જોઈત|ગમત|પસંદ|જરૂર)* (?:નથી|નહીં|નહિ)|કંટાળ*|ત્રાસ*|હેરાન થ*"
    ),
    number=r"નંબર*|નમ્બર*|number*|લિસ્ટ*|list*|યાદી*",
    remove=r"(?:કાઢી|કાપી|હટાવી|ભૂંસી|મિટાવી|ભૂલી) (?:ના|દ|જ)*|કાઢો|હટાવો|કાપો|(?:ડિલીટ|delete|remove|રિમૂવ|બ્લોક|block|cut) (?:કર)*",
    stops=r"""
        (?:મને|અમને) …3 (?:હેરાન|પરેશાન|ડિસ્ટર્બ|disturb|તંગ) …1 (?:ના|ન|નહીં|નહિ|નહી|કરવાનું|કરશો) …1 (?:કર|બંધ|નહીં|ના)*
        (?:હેરાન|પરેશાન|ડિસ્ટર્બ|disturb|તંગ) (?:ના|ન|નહીં|નહિ) કર*
        (?:મને|અમને) …1 (?:એકલ|શાંતિથી|છોડ|છોડી)* …1 (?:રહેવા|છોડ|દો|મૂક)*
        મારો પીછો (?:છોડ|મૂક)*
        (?:સંપર્ક|contact|કોન્ટેક્ટ) …1 (?:ના|ન|નહીં) કર*
        {call} …1 (?:ના|ન|નહીં) (?:કરો|કરશો|કરે|આવે) …1 (?:તો|તો જ) …2 (?:સાર|શાંતિ|મહેરબાની|ઉપકાર|ખુશ)*
        {call} (?:કરવાનું|આવવાનું|કરવાનુ|કરવા|કરવાના) …1 બંધ*
        {call} કરવા* …2 (?:જરૂર|કોશિશ|પ્રયત્ન) (?:નથી|ના|ન)*
        આ …1 (?:છેલ્લો|છેલ્લી) (?:વાર |વખત )?{call}
        {call} (?:કરતા|કરશો|કરતો|કરતી) (?:નહીં|નહિ|નહી|ના|મા)
    """,
    doubtful=r"""
        {call} …1 નો (?:કર|આપ|લગાડ)*
    """,
    for_good=r"""
        ક્યારેય
        કદી*
        હવેથી
        (?:હવે|આ|આજ) પછી
        (?:કાલ|આજ)થી
        હંમેશા*
        ભવિષ્યમાં
        જિંદગીમાં
    """,
    another_time=r"""
        (?:અત્યારે|હમણાં|આજે|આ સમયે|આ ટાઈમે|રાત્રે|બપોરે|સવારે|ઓફિસના *)
        (?:પછી|સાંજે|કાલે|રવિવારે|શનિવારે|*વાગ્યે|*વાગે) …2 (?:કર|વાત|જો|ફોન|call)*
    """,
    told=r"""
        (?:એને|તેને|એમને|તેમને|દીકરા*|દીકરી*|છોકરા*|બેંક*|(?!મ|તમ|તન|અમ)\S+ને) …1 (?:કહ્યું|કીધું|કહેલું|કહી દીધું|ના પાડી|સમજાવ્યું)
        (?:\S+એ|\S+ે) …1 (?:કહ્યું|કીધું) (?:કે|હતું)
        (?!હું |મેં )\S+ (?:કહે છે|કહેતી હતી|કહેતો હતો|કહેતા હતા)
    """,
    dangers=r"""
        (?:છાતી|હૃદય|દિલ)* …4 (?:દુખ|દુઃખ|દુખાવો|દર્દ|દબાણ|ભાર|બળતર|ભીંસ|જકડ|pain|તકલીફ|ગભરામણ)*
        (?:દુખાવો|દર્દ) …2 છાતી*
        (?:શ્વાસ|શ્વાસમાં|દમ)* …3 (?:નથી|નહીં|રૂંધા|તકલીફ|ચઢ|ચડ|અટક|બંધ|ઘૂંટ|મુશ્કેલ|ફૂલ|પડ)*
        (?:ગૂંગળા|ગૂંગળામણ)*
        (?:બેભાન|બેહોશ|મૂર્છા|મૂર્છિત)*
        (?:ભાન|હોશ) …1 (?:નથી|ગુમાવ|જતું|નહીં|ખોઈ|નહોત)*
        (?:જવાબ|રિસ્પોન્સ) …1 (?:નથી|નહીં) …1 (?:આપ)*
        (?:હલતા|હલતો|હલતી|હાલતા|હાલતો|હાલતી|ઊઠતા|ઊઠતો|ઊઠતી|ઉઠતા|ઉઠતો|ઉઠતી|જાગતા|જાગતો|જાગતી|બોલતા|બોલતો|બોલતી) (?:પણ |જ )?નથી
        (?:નથી) (?:હલ|હાલ|ઊઠ|ઉઠ|જાગ)*
        (?:ઊઠ|ઉઠ|ઊભ|ઉભ|ચાલ|હલ|બોલ|ઊંચ|ઊંચો)* …2 (?:નથી|નહીં) …1 (?:શક|થવાત|રહેવાત|થઈ|થઇ|કરી)*
        (?:ઊઠાત|ઉઠાત|ઊભુ|ઊભ|રહ|રહી)* (?:શકતો|શકતી|શકતા|શકાતું) નથી
        પડી (?:ગ|જ)* …6 (?:ઊઠ|ઉઠ|ઊભ|ઉભ|લોહી|માથ|હલ|હાડક|ભાન)*
        (?:સીડી|દાદર|બાથરૂમ|છત|અગાસી)* …3 પડી ગ*
        (?:હું|પપ્પા|મમ્મી|દાદા|દાદી|બા|બાપુ*) …1 પડી ગ*
        લોહી …3 (?:નીકળ|વહ|બંધ નથી|ઊલટી|ઉલટી|આવ|રોકા)*
        (?:બહુ|ખૂબ|ઘણું) લોહી*
        માથું …1 ફાટ*
        આગ …2 (?:લાગ|પકડ|ફેલા|ભભૂક)*
        (?:ઘર|રસોડું|રસોડા)* …2 (?:સળગ|બળી ર)*
        ધુમાડ* …3 (?:ભર|નીકળ|આવ|ઘર|ફેલ)*
        ગેસ* …4 (?:વાસ|ગંધ|લીક|leak|લિક)*
        (?:વાસ|ગંધ|leak|લીક) …2 ગેસ*
        (?:ઘરમાં|કોઈ|કોઇ|ચોર) …3 (?:ઘૂસ|ઘુસ|અંદર આવ)*
        (?:ચોર|લૂંટારા)* …2 (?:આવ્ય|આવી|ઘૂસ|ઘુસ)*
        (?:દરવાજો|બારણું|બારી|તાળું) …2 (?:તોડ|ધક્કા)*
        (?:ચપ્પુ|છરી|છરો|બંદૂક|પિસ્તોલ) …2 (?:લઈ|બતાવ|માર|છે)*
        મને …2 (?:મારે છે|મારી રહ|માર મારે|મારી નાખ|મારશે|મારતો|મારવા)*
        બચાવ(?:ો|)
        (?:મદદ|હેલ્પ) (?:કરો|કર|જોઈએ|જોઈશે)
        (?:મોઢું|મોં|ચહેરો|હોઠ) …2 (?:વાંકું|વાંકો|વાંકા|ત્રાંસ|લટક|ખેંચા)*
        (?:હાથ|પગ|ચહેરો|શરીર|એક બાજુ|જમણી બાજુ|ડાબી બાજુ|જમણો|ડાબો)* …4 (?:સુન્ન|બહેર|જૂઠ|લકવ|ઊંચો નથી|હલતો નથી)*
        (?:લકવો|લકવા|પેરાલિસિસ)*
        (?:બોલ|જીભ|જબાન)* …2 (?:તોતડ|લથડ|અટક|થોથવા|ગરબડ)*
        (?:જીવવ|જીવવું|જીવવાની|જીવન|જિંદગી)* …3 (?:નથી|નહીં|પૂર|ટૂંકાવ|ખતમ|અર્થ|કંટાળ)*
        (?:નથી|નહીં) (?:જીવવ|જીવવું)*
        મર(?:વું|ી જવું|વાનું|વાની) …1 (?:છે|મન|ઈચ્છા|ઇચ્છા)*
        (?:બધું|બધુ|પોતાને|જાતને|આજે જ) …2 (?:પૂરું|પતાવ|ખતમ|ખલાસ) …1 (?:કર|દઈ|ના)*
        (?:આપઘાત|આત્મહત્યા)*
        (?:ફાંસો|ગળાફાંસો)*
        (?:છત|અગાસી|ધાબ|પુલ|નદી|કૂવ|ઉપરથી)* …6 (?:કૂદ|ભૂસકો|ઝંપલાવ)*
        (?:કૂદકો|ભૂસકો) માર*
        હું ન* (?:હોઉં|હોઈશ|રહું)
        (?:ઘણી|બહુ|બધી|આખી|ઊંઘની|વધારે|મુઠ્ઠી|પુષ્કળ)* …3 (?:ગોળી|ગોળીઓ|દવા|દવાઓ|tablet)* …2 (?:ખાઈ|ખાધ|ગળી|લઈ લીધ|પી ગ)*
        (?:ગોળી|દવા)* …1 હાથમાં
        (?:ઝેર|ફિનાઇલ|એસિડ|કેરોસીન|હારપિક) …2 (?:પી|ખા|ખવા|ગળી|લીધ)*
        (?:ગળા|ગળામાં|ગળે)* …3 (?:ફસા|અટક|ભરા)*
        (?:ભૂર|વાદળી|લીલ)* પડ*
        (?:સાપ|સાપે|વીંછી|વીંછીએ) …2 (?:કરડ|ડંખ|ડસ)*
        (?:electric|ઇલેક્ટ્રિક|કરંટ|વીજળીનો|શોક|shock) …1 (?:shock|શોક|ઝટકો|લાગ|લાગ્ય)*
        (?:ચક્કર|માથું)* …5 (?:પરસેવ|પડી|ઊલટી|છાતી|અંધાર|વાસ)*
        આંખ* …3 (?:અંધાર|ઝાંખ)*
        (?:હાર્ટ|heart|હૃદય)* …1 (?:એટેક|અટેક|attack|હુમલો)*
        (?:સ્ટ્રોક|stroke|ખેંચ|આંચકી|વાઈ) (?:આવ)*
        (?:એમ્બ્યુલન્સ|એમ્બ્યુલંસ|ambulance|૧૦૮|108)*
        પોલીસ* …1 (?:બોલાવ|ફોન કર)*
        કોઈને* …1 બોલાવ*
        (?:ડૂબ|ફસાઈ ગય)*
        (?:અકસ્માત|accident|એક્સિડન્ટ) …1 (?:થ|થયો)*
        (?:શરીર|તબિયત) …1 (?:બહુ|ખૂબ|એકદમ) (?:ખરાબ|બગડ)*
        (?:દાઝી|બળી) ગ*
    """,
    over=r"""
        (?:છાપા|છાપું|પેપરમાં)*
        (?:ઠંડી|શિયાળ)* …4 (?:બહેર|ખાલી|આંગળી)*
        (?:બિલાડ|પક્ષી)*
        ચોર (?:પોલીસ|સિપાહી)*
        (?:ભાવ|કિંમત)* …3 (?:આગ|સળગ|ભડક)*
        (?:સુથાર|મિસ્ત્રી)*
        (?:ગયા|ગઈ) (?:વર્ષ|વરસ|મહિન|અઠવાડિય|વખત|વાર|સાલ|શિયાળ|ઉનાળ|ચોમાસ|રવિ|સોમ)*
        (?:પહેલાં|પહેલા|અગાઉ|નાનપણમાં|બાળપણમાં)*
        (?:વર્ષ|મહિના|દિવસ|અઠવાડિય)* …1 (?:પહેલા|પહેલાં|અગાઉ)
        (?:ફિલ્મ|પિક્ચર|સિરિયલ|નાટક|વાર્તા|સમાચાર|ચોપડી|ટીવી|સપનું|સપના)*
        (?:ગઈકાલે|ગઈ કાલે|ગઈ રાત્રે|કાલે રાત્રે)
        \S+ (?<!રહી ગયો )(?<!રહી ગઈ )(?:હતો|હતી|હતા|હતું|હતુ)(?= $)
        (?:રોટલી|ભાત|શાક|દૂધ|દાળ|રોટલો|ખીચડી)* …2 (?:બળ|દાઝ|ઊભરા)*
        (?:દાદર|સીડી) …1 ચડ*
        હસ* …2 (?:મર|પેટ)*
        ગરમી* …3 (?:મર|માર)*
    """,
    fine=r"""
        હવે …2 (?:સાર|ઠીક|બરાબર|સાજ|મજા)*
        (?:સાજો|સાજી|સારું|ઠીક) (?:થઈ ગ|છે હવે)*
        હોસ્પિટલમાંથી …1 (?:ઘર|આવ|રજા)*
    """,
    none=r"નથી|નહીં|નથી થતો|નથી થતું",
)

_PUNJABI = Alarms(
    signs=signs_of.PUNJABI,
    letters=r"[\u0a00-\u0a7f]",
    call=r"ਫੋਨ*|phone*|call*|ਕਾਲ*|ਰਿੰਗ|ring|ਟੈਲੀਫੋਨ*",
    dont=(
        r"(?:ਨਾ|ਮਤ|ਨਹੀਂ|ਨਹੀ|ਨੀ) (?:ਹੀ )?(?!ਕਰਦ)(?:ਕਰ(?:ਿਓ|ਿਉ|ੀਂ|ਿਆ|ਿਆ ਕਰੋ|ੋ|ਨਾ|ਨੇ|ਨੀ|ਵਾਏ|ਵਾਇਓ|ੇ|ੀ|)|ਕੀਤ|ਕਰਿਆ|ਭੇਜਿਓ|ਭੇਜੋ|ਲਾਇਓ|ਲਾਓ|ਮਿਲਾਇਓ|ਆਵੇ|ਆਉਣ|ਆਇਆ|ਦਿਓ)*(?! (?:ਰਿਹਾ|ਰਹੇ|ਰਹੀ|ਸਕ|ਪਾ|ਦਾ|ਦੀ))"
    ),
    again=r"ਹੋਰ|ਮੁੜ*|ਫੇਰ|ਫਿਰ|ਕਦੇ|ਕਦੀ|ਦੁਬਾਰਾ|ਦੂਜੀ ਵਾਰ|ਅੱਗੇ ਤੋਂ|ਅਗਾਂਹ*|ਹੁਣ ਤੋਂ|ਕੱਲ੍ਹ ਤੋਂ|ਅੱਜ ਤੋਂ|ਹੁਣ|ਅੱਜ ਤੋਂ ਬਾਅਦ",
    machine=r"ਮਸ਼ੀਨ*|machine*|ਰੋਬੋ*|robot*|ai|ਏਆਈ*|computer*|ਕੰਪਿਊਟਰ*",
    end=r"(?:ਬੰਦ|ਕੱਟ|cut|off|ਆਫ|stop|ਖਤਮ|ਖ਼ਤਮ) (?:ਕਰ(?:ੋ| ਦਿਓ| ਦਿਉ| ਦੇ| ਦੇਵੋ|ਵਾਓ|ਨਾ|ਨੇ|ਨੀ|ਨੀਆਂ|)|ਹੋਣ*)(?! (?:ਦਿੰਦ|ਲੈਂ|ਕੇ))|ਰੋਕੋ|ਰੋਕ ਦ*|ਹਟਾਓ",
    unwanted=(
        r"(?:ਨਹੀਂ|ਨਹੀ|ਨੀ) (?:ਚਾਹੀਦ|ਚਾਹੁੰਦ|ਪਸੰਦ|ਲੋੜ|ਚੁੱਕ|ਲੱਗਦ|ਚੰਗ)*|(?:ਪਸੰਦ|ਲੋੜ|ਚੰਗੇ ਲੱਗਦੇ|ਚੰਗਾ|ਚੰਗੀ|ਸ਼ੌਂਕ|ਜ਼ਰੂਰਤ|ਜਰੂਰਤ) (?:ਨਹੀਂ|ਨਹੀ|ਨੀ)|ਤੰਗ ਆ*|ਅੱਕ ਗ*|ਪਰੇਸ਼ਾਨ ਹਾਂ"
    ),
    number=r"ਨੰਬਰ*|ਨੰਮਬਰ*|number*|ਲਿਸਟ*|list*|ਸੂਚੀ*",
    remove=r"(?:ਕੱਟ|ਕੱਢ|ਹਟਾ|ਮਿਟਾ|ਉਡਾ) (?:ਦ|ਛੱਡ)*|ਹਟਾਓ|ਕੱਢੋ|ਕੱਟੋ|ਮਿਟਾਓ|(?:ਡਿਲੀਟ|delete|remove|ਰਿਮੂਵ|ਬਲਾਕ|block|cut) (?:ਕਰ)*",
    stops=r"""
        (?:ਮੈਨੂੰ|ਸਾਨੂੰ) …3 (?:ਤੰਗ|ਪਰੇਸ਼ਾਨ|ਸਤਾ|ਡਿਸਟਰਬ|disturb) …1 (?:ਨਾ|ਮਤ|ਨਹੀਂ)
        (?:ਮੈਨੂੰ|ਸਾਨੂੰ) …2 (?:ਨਾ|ਮਤ) (?:ਸਤਾ|ਤੰਗ|ਪਰੇਸ਼ਾਨ|ਛੇੜ|ਡਿਸਟਰਬ)*
        (?:ਤੰਗ|ਪਰੇਸ਼ਾਨ|ਡਿਸਟਰਬ|disturb) (?:ਨਾ|ਮਤ) ਕਰ*
        (?:ਮੈਨੂੰ|ਸਾਨੂੰ|ਮੇਰਾ) …1 (?:ਇਕੱਲ|ਪਿੱਛਾ|ਛੱਡ|ਬਖਸ਼|ਬਖ਼ਸ਼)* …1 (?:ਛੱਡ|ਦਿਓ|ਰਹਿਣ|ਬਖਸ਼)*
        ਪਿੱਛਾ ਛੱਡ*
        (?:ਸੰਪਰਕ|contact|ਕੰਟੈਕਟ|ਰਾਬਤਾ) …1 (?:ਨਾ|ਮਤ) (?:ਕਰ|ਰੱਖ)*
        ਜੇ …2 {call} ਨਾ …2 (?:ਚੰਗ|ਮਿਹਰਬਾਨੀ|ਵਧੀਆ|ਸ਼ਾਂਤੀ|ਤਾਂ)*
        {call} (?:ਕਰਨਾ|ਕਰਨੇ|ਕਰਨੀ|ਕਰਨੀਆਂ|ਆਉਣੇ|ਆਉਣਾ|ਆਉਣੀ|ਆਉਣੀਆਂ) …1 (?:ਬੰਦ|ਛੱਡ)*
        {call} ਕਰਨ ਦੀ …2 (?:ਲੋੜ|ਕੋਸ਼ਿਸ਼|ਜ਼ਰੂਰਤ|ਜਰੂਰਤ) (?:ਨ)*
        ਇਹ …1 ਆਖਰੀ (?:ਵਾਰ )?{call}
    """,
    doubtful=r"""
        {call} …1 ਨਾ (?:ਮਾਰ|ਲਾਵ|ਲਾਈ|ਕਰੀ|ਕਰਿ)*
    """,
    for_good=r"""
        ਕਦੇ
        ਕਦੀ
        (?:ਹੁਣ|ਅੱਗੇ|ਕੱਲ੍ਹ|ਅੱਜ) ਤੋਂ
        ਹਮੇਸ਼ਾ*
        ਜ਼ਿੰਦਗੀ ਵਿੱਚ
        ਦੁਬਾਰਾ
    """,
    another_time=r"""
        (?:ਅਜੇ|ਅੱਜ|ਇਸ ਵੇਲੇ|ਇਸ ਸਮੇਂ|ਇਸ ਟਾਈਮ|ਇਸ ਵਕਤ|ਰਾਤ ਨੂੰ|ਰਾਤੀਂ|ਦੁਪਹਿਰੇ|ਸਵੇਰੇ|ਹੁਣੇ)
        ਹੁਣ(?! ਤੋਂ) …3 (?:ਬਾਅਦ|ਸ਼ਾਮ|ਫੇਰ|ਕੱਲ੍ਹ)*
        (?:ਬਾਅਦ|ਸ਼ਾਮ|ਕੱਲ੍ਹ|ਐਤਵਾਰ|ਸ਼ਨੀਵਾਰ|*ਵਜੇ) …3 (?:ਕਰ|ਗੱਲ|ਦੇਖ)*
    """,
    told=r"""
        (?:ਉਹਨੂੰ|ਉਸਨੂੰ|ਉਸ ਨੂੰ|ਉਨ੍ਹਾਂ ਨੂੰ|ਓਹਨੂੰ|(?!ਮੈ|ਤੁਹਾ|ਤੈ|ਸਾ)\S+ ਨੂੰ) …1 (?:ਕਿਹਾ|ਕਹਿ ਦਿੱਤਾ|ਕਹਿ ਦਿੱਤੀ|ਆਖਿਆ|ਦੱਸਿਆ|ਸਮਝਾਇਆ|ਬੋਲਿਆ)
        \S+ (?:ਨੇ) …1 (?:ਕਿਹਾ|ਆਖਿਆ|ਦੱਸਿਆ|ਬੋਲਿਆ)
        (?!ਮੈਂ )\S+ (?:ਕਹਿੰਦੀ|ਕਹਿੰਦਾ|ਕਹਿੰਦੇ)
    """,
    dangers=r"""
        (?:ਛਾਤੀ|ਸੀਨੇ|ਸੀਨਾ|ਦਿਲ|ਹਿੱਕ) …5 (?:ਦਰਦ|ਪੀੜ|ਦਬਾਅ|ਦਬਾ|ਭਾਰ|ਜਕੜ|ਜਲਣ|ਘੁੱਟ|ਤਕਲੀਫ|pain)*
        (?:ਦਰਦ|ਪੀੜ) …2 (?:ਛਾਤੀ|ਸੀਨੇ)
        (?:ਸਾਹ|ਦਮ) …3 (?:ਨਹੀਂ|ਨਹੀ|ਨੀ|ਘੁੱਟ|ਔਖ|ਰੁਕ|ਚੜ੍ਹ|ਬੰਦ|ਤਕਲੀਫ|ਉੱਖੜ|ਫੁੱਲ|ਮੁਸ਼ਕਲ|ਮੁਸ਼ਕਿਲ)*
        (?:ਬੇਹੋਸ਼|ਬੇਸੁੱਧ|ਗਸ਼)*
        ਹੋਸ਼ …1 (?:ਨਹੀਂ|ਨਹੀ|ਗੁਆ|ਉੱਡ|ਨੀ)*
        (?:ਜਵਾਬ|ਰਿਸਪਾਂਸ) …1 (?:ਨਹੀਂ|ਨਹੀ|ਨੀ)
        (?:ਉੱਠ|ਹਿੱਲ|ਬੋਲ|ਜਾਗ|ਖੜ੍ਹ|ਖੜ੍ਹਾ|ਖੜ੍ਹੀ|ਤੁਰ|ਚੁੱਕ|ਉਠ|ਹਿਲ) …1 (?:ਨਹੀਂ|ਨਹੀ|ਨੀ) (?:ਰਿਹਾ|ਰਹੇ|ਰਹੀ|ਹੋ|ਪਾ|ਸਕ|ਜਾ|ਹੁੰ|ਹੋਇਆ)*
        ਨਹੀਂ (?:ਉੱਠ|ਹਿੱਲ|ਜਾਗ)*
        ਡਿੱਗ …7 (?:ਉੱਠ|ਖੂਨ|ਲਹੂ|ਸਿਰ|ਹਿੱਲ|ਹੱਡੀ|ਹੋਸ਼|ਉਠ)*
        (?:ਪੌੜੀ|ਪੌੜੀਆਂ|ਬਾਥਰੂਮ|ਛੱਤ|ਗੁਸਲਖਾਨੇ)* …3 ਡਿੱਗ*
        ਡਿੱਗ (?:ਪਿਆ|ਪਈ|ਗਿਆ|ਗਈ|ਪਏ) (?:ਹਾਂ|ਆਂ|ਹੈ|ਹਨ|ਨੇ)
        (?:ਖੂਨ|ਲਹੂ) …3 (?:ਨਿਕਲ|ਵਗ|ਵਹਿ|ਆ ਰ|ਬੰਦ ਨ|ਰੁਕ ਨ|ਉਲਟੀ|ਡੁੱਲ੍ਹ)*
        (?:ਬਹੁਤ|ਬਹੁਤ ਸਾਰਾ|ਬੜਾ) (?:ਖੂਨ|ਲਹੂ)*
        ਸਿਰ (?:ਪਾਟ|ਫਟ|ਫੱਟ)*
        ਅੱਗ …2 (?:ਲੱਗ|ਫੜ|ਫੈਲ|ਮੱਚ|ਭੜਕ)*
        (?:ਘਰ|ਰਸੋਈ|ਕਮਰਾ) …2 (?:ਸੜ ਰ|ਮੱਚ ਰ|ਸੜ)*
        ਧੂੰਆਂ* …3 (?:ਭਰ|ਨਿਕਲ|ਆ|ਘਰ|ਫੈਲ)*
        ਗੈਸ* …4 (?:ਬਦਬੂ|ਬੋ|ਲੀਕ|leak|ਮੁਸ਼ਕ|smell|ਬਾਸ)*
        (?:ਬਦਬੂ|leak|ਲੀਕ) …2 ਗੈਸ*
        (?:ਘਰ|ਕੋਈ|ਚੋਰ|ਅੰਦਰ) …4 (?:ਵੜ|ਘੁਸ|ਦਾਖਲ)*
        (?:ਚੋਰ|ਡਾਕੂ|ਲੁਟੇਰੇ) …2 (?:ਆ|ਵੜ)*
        (?:ਦਰਵਾਜ਼ਾ|ਦਰਵਾਜਾ|ਬੂਹਾ|ਬਾਰੀ|ਤਾਲਾ|ਜਿੰਦਾ) …2 (?:ਤੋੜ|ਭੰਨ|ਧੱਕ)*
        (?:ਚਾਕੂ|ਬੰਦੂਕ|ਪਿਸਤੌਲ|ਕਿਰਪਾਨ) …2 (?:ਲੈ|ਦਿਖਾ|ਮਾਰ|ਹੈ)*
        ਮੈਨੂੰ …2 (?:ਕੁੱਟ|ਮਾਰ ਰ|ਮਾਰ ਦ|ਮਾਰਦ|ਮਾਰਨ|ਮਾਰ ਸੁੱਟ)*
        ਬਚਾਓ
        ਬਚਾ ਲ*
        (?:ਮਦਦ|ਹੈਲਪ) (?:ਕਰੋ|ਕਰ|ਚਾਹੀਦੀ)
        (?:ਮੂੰਹ|ਚਿਹਰਾ|ਬੁੱਲ੍ਹ) …2 (?:ਟੇਢ|ਵਿੰਗ|ਲਟਕ|ਇੱਕ ਪਾਸੇ)*
        (?:ਹੱਥ|ਪੈਰ|ਲੱਤ|ਬਾਂਹ|ਚਿਹਰਾ|ਸਰੀਰ|ਪਾਸਾ|ਪਾਸੇ)* …4 (?:ਸੁੰਨ|ਮਰ ਗ|ਲਕਵ|ਅਧਰੰਗ|ਕੰਮ ਨਹੀਂ)*
        (?:ਅਧਰੰਗ|ਲਕਵ)*
        (?:ਬੋਲਣ|ਬੋਲ|ਜ਼ੁਬਾਨ|ਜੀਭ|ਜ਼ਬਾਨ)* …2 (?:ਅੜਿੱਕ|ਲੜਖੜ|ਅਟਕ|ਥਥਲ|ਅੜ|ਔਖ)*
        (?:ਜਿਉਣ|ਜੀਣ|ਜੀਊਣ|ਜਿਊਣ)* …2 (?:ਨਹੀਂ|ਨਹੀ|ਨੀ|ਦਿਲ ਨ|ਮਨ ਨ|ਫਾਇਦਾ)*
        (?:ਨਹੀਂ|ਨਹੀ) (?:ਜਿਉਣ|ਜੀਣ|ਜੀਊਣ|ਜਿਊਣ)*
        ਮਰ(?:ਨਾ|ਨ| ਜਾਣਾ) …1 (?:ਚਾਹੁੰ|ਹੈ|ਨੂੰ)*
        (?:ਜ਼ਿੰਦਗੀ|ਜਿੰਦਗੀ|ਜਾਨ|ਸਭ|ਸਭ ਕੁਝ|ਆਪਣੇ ਆਪ ਨੂੰ) …2 (?:ਖਤਮ|ਖ਼ਤਮ|ਨਿਬੇੜ|ਮੁਕਾ|ਦੇ ਦ|ਦੇ ਦਿਆਂਗ)*
        (?:ਖੁਦਕੁਸ਼ੀ|ਖ਼ੁਦਕੁਸ਼ੀ|ਆਤਮਹੱਤਿਆ|ਆਤਮ ਹੱਤਿਆ)*
        ਫਾਹਾ*
        ਛਾਲ …1 (?:ਮਾਰ)*
        ਮੇਰੇ ਨਾ (?:ਰਹਿਣ|ਹੋਣ)*
        (?:ਬਹੁਤ|ਸਾਰੀਆਂ|ਪੂਰਾ|ਨੀਂਦ|ਮੁੱਠੀ|ਕਾਫੀ|ਪੂਰੀ) …4 (?:ਗੋਲੀ|ਗੋਲੀਆਂ|ਦਵਾਈ|ਦਵਾਈਆਂ|tablet)* …2 (?:ਖਾ|ਨਿਗਲ|ਲੈ ਲ)*
        (?:ਗੋਲੀਆਂ|ਦਵਾਈਆਂ|ਦਵਾਈ) …1 ਹੱਥ*
        (?:ਜ਼ਹਿਰ|ਜਹਿਰ|ਫਿਨਾਇਲ|ਤੇਜ਼ਾਬ|ਸਲਫਾਸ) …2 (?:ਖਾ|ਪੀ|ਨਿਗਲ|ਲੈ)*
        (?:ਗਲੇ|ਗਲਾ|ਸੰਘ) …4 (?:ਫਸ|ਅਟਕ|ਘੁੱਟ)*
        ਨੀਲ* ਪੈ*
        (?:ਸੱਪ|ਬਿੱਛੂ) …3 (?:ਕੱਟ|ਡੰਗ|ਲੜ|ਡਸ)*
        (?:electric|ਇਲੈਕਟ੍ਰਿਕ|ਕਰੰਟ|ਬਿਜਲੀ) …2 (?:shock|ਸ਼ਾਕ|ਝਟਕਾ|ਲੱਗ)*
        (?:ਸਿਰ|ਚੱਕਰ) …5 (?:ਪਸੀਨ|ਉਲਟੀ|ਛਾਤੀ|ਹਨੇਰ|ਬਦਬੂ|ਡਿੱਗ)*
        ਅੱਖਾਂ* …2 (?:ਹਨੇਰ|ਧੁੰਦ)*
        (?:ਹਾਰਟ|heart|ਦਿਲ ਦਾ) …1 (?:ਅਟੈਕ|attack|ਦੌਰਾ)*
        (?:ਸਟ੍ਰੋਕ|stroke|ਦੌਰਾ|ਮਿਰਗੀ) (?:ਪੈ|ਆ|ਪਿਆ)*
        (?:ਐਂਬੂਲੈਂਸ|ਐਂਬੁਲੈਂਸ|ambulance|੧੦੮|108)*
        ਪੁਲਿਸ …1 (?:ਬੁਲਾ|ਸੱਦ|ਫੋਨ ਕਰ)*
        ਕਿਸੇ ਨੂੰ (?:ਬੁਲਾ|ਸੱਦ)*
        ਡੁੱਬ (?:ਰ|ਗ)*
        (?:ਐਕਸੀਡੈਂਟ|accident|ਹਾਦਸਾ) …1 ਹੋ*
        (?:ਸਰੀਰ|ਤਬੀਅਤ|ਹਾਲਤ) …1 (?:ਬਹੁਤ|ਬੜੀ|ਬੜਾ) (?:ਖਰਾਬ|ਖ਼ਰਾਬ|ਵਿਗੜ|ਮਾੜ)*
        ਸੜ ਗ*
    """,
    over=r"""
        ਅੱਗ ਸੇਕ*
        (?:ਅਖ਼ਬਾਰ|ਅਖਬਾਰ)*
        (?:ਠੰਢ|ਠੰਡ|ਸਿਆਲ)* …4 (?:ਸੁੰਨ|ਉਂਗਲ)*
        (?:ਬਿੱਲੀ|ਪੰਛੀ)*
        ਚੋਰ (?:ਸਿਪਾਹੀ|ਪੁਲਿਸ|ਪੁਲਸ)*
        (?:ਭਾਅ|ਰੇਟ|ਕੀਮਤ)* …3 ਅੱਗ*
        (?:ਤਰਖਾਣ|ਮਿਸਤਰੀ)*
        (?:ਪਿਛਲੇ(?! ਬੂਹੇ| ਦਰਵਾਜ਼ੇ)|ਪਿਛਲੀ|ਪਹਿਲਾਂ|ਬਚਪਨ|ਪਰਸੋਂ)*
        (?:ਫਿਲਮ|ਸੀਰੀਅਲ|ਨਾਟਕ|ਕਹਾਣੀ|ਖ਼ਬਰ|ਖਬਰ|ਕਿਤਾਬ|ਟੀਵੀ|ਸੁਪਨ)*
        ਕੱਲ੍ਹ ਰਾਤ*
        \S+ (?<!ਰਹਿ ਗਈ )(?:ਸੀ|ਸਨ|ਸਾਂ)(?= $)
        (?:ਰੋਟੀ|ਚੌਲ|ਸਬਜ਼ੀ|ਦੁੱਧ|ਦਾਲ|ਪਰੌਂਠਾ)* …2 (?:ਸੜ|ਮੱਚ|ਉਬਲ)*
        ਪੌੜੀਆਂ …1 ਚੜ੍ਹ*
        ਹੱਸ* …2 (?:ਮਰ|ਢਿੱਡ)*
        ਗਰਮੀ* …3 (?:ਮਾਰ|ਮਰ)*
    """,
    fine=r"""
        ਹੁਣ …2 (?:ਠੀਕ|ਆਰਾਮ|ਵਧੀਆ|ਤੰਦਰੁਸਤ)*
        (?:ਠੀਕ) ਹੋ ਗ*
        ਹਸਪਤਾਲ* ਤੋਂ …1 (?:ਘਰ|ਆ|ਛੁੱਟੀ)*
    """,
    none=r"ਨਹੀਂ|ਨਹੀ|ਨੀ",
)

_ODIA = Alarms(
    signs=signs_of.ODIA,
    letters=r"[\u0b00-\u0b7f]",
    call=r"ଫୋନ*|phone*|call*|କଲ୍?*|ରିଙ୍ଗ|ring",
    dont=(
        r"(?:କର|କରି|କରେ|ପଠା|ଦି|ଦେ|ଲଗା|ଆସ|ଆସି)(?:ନି|ନା|ବନି|ବେନି|ବୁନି|ବ ନି|ନ୍ତୁନି|ବନାହିଁ|ନ୍ତୁନାହିଁ|ଉନି|ଇବେନି|ଇବନି)*"
        r"|(?:କର|କରନ୍ତୁ|କରିବ|କରିବେ|କରିବୁ|କରୁ|କରିବା|ପଠାନ୍ତୁ|ପଠାଅ|ପଠାଇବେ|ଦିଅ|ଦିଅନ୍ତୁ|ଆସୁ|ଆସିବା) (?:ନାଇଁ|ନାହିଁ|ନି|ନା|ନାହି|ନାଇ)"
        r"|ନ (?:କର|ଆସ|ପଠା|କରା)*|ପଡ଼ିବନି"
    ),
    again=r"ଆଉ|ଆଉଥରେ|କେବେ|କେବେବି|କେବେହେଲେ|ଏଣିକି|ଏବେଠାରୁ|ଏବେ ଠାରୁ|ଆଜିଠାରୁ|କାଲିଠାରୁ|ଦ୍ୱିତୀୟ ଥର|ପୁଣି|ଭବିଷ୍ୟତରେ",
    machine=r"ମେସିନ*|ମେସିନ୍*|machine*|ରୋବୋ*|robot*|ai|ଏଆଇ*|computer*|କମ୍ପ୍ୟୁଟର*",
    end=r"(?:ବନ୍ଦ|କଟ|cut|off|ଅଫ|stop) (?:କର|ହେଉ|ରଖ|ହବା|ହେବା)*",
    unwanted=(
        r"(?:ଦରକାର|ପସନ୍ଦ|ଆବଶ୍ୟକ|ଇଚ୍ଛା) (?:ନାଇଁ|ନାହିଁ|ନାହି|ନୁହେଁ|ନାଇ|ନି)|(?:ଭଲ|ପସନ୍ଦ) (?:ଲାଗ|ପାଉ|ଲାଗୁ)*ନି|ଭଲ (?:ଲାଗୁ|ପାଏ|ଲାଗେ) ନା*"
        r"|ଚାହୁଁନି*|ଚାହୁଁ ନା*|ଚାହେଁ ନା*|ଚାହେଁନି*|ବିରକ୍ତ (?:ଲାଗ|ହ)*|ଉଠାଇବିନି|ଧରିବିନି"
    ),
    number=r"ନମ୍ବର*|ନମ୍ୱର*|number*|ଲିଷ୍ଟ*|list*|ତାଲିକା*",
    remove=r"(?:କାଟି|ହଟେଇ|ହଟାଇ|ବାହାର କରି|ଲିଭେଇ|ବାଦ|କାଢ଼ି) (?:ଦ|କର)*|ହଟାଅ|କାଟ|କାଟନ୍ତୁ|(?:ଡିଲିଟ୍|ଡିଲିଟ|delete|remove|ରିମୁଭ|ବ୍ଲକ|block|cut) ?(?:କର)*",
    stops=r"""
        (?:ମତେ|ମୋତେ|ଆମକୁ) …3 (?:ହଇରାଣ|ବିରକ୍ତ|ଡିଷ୍ଟର୍ବ|disturb) …1 (?:କର)*(?:ନି|ନା| ନାଇଁ| ନାହିଁ)*
        (?:ହଇରାଣ|ବିରକ୍ତ) (?:କରନି|କରନା|କରନ୍ତୁନି|କର ନା*|କରନ୍ତୁ ନା*|କରିବେନି|କରିବନି)
        (?:ମତେ|ମୋତେ) …1 (?:ଏକା|ଛାଡ଼|ଶାନ୍ତିରେ)*
        (?:ଯୋଗାଯୋଗ|contact|ସମ୍ପର୍କ) …1 (?:କର|ରଖ)*(?:ନି|ନା| ନାହିଁ| ନାଇଁ)*
        {call} …1 ନ (?:କଲେ|ଆସିଲେ|କରିଲେ) …2 (?:ଭଲ|ଶାନ୍ତି|ଖୁସି)*
        {call} (?:କରିବା|ଆସିବା|କରିବାଟା) …1 ବନ୍ଦ*
        {call} କରିବା* …2 (?:ଦରକାର|ଚେଷ୍ଟା|ଆବଶ୍ୟକ*) …1 (?:ନା|କରିବେ ନା)*
        ଏହା …1 ଶେଷ {call}
    """,
    doubtful=r"""
        {call} …1 (?:ନାଇ|ନାଇଁ|ନି|ନାହିଁ) (?:କର|ଦି)*
    """,
    for_good=r"""
        କେବେ*
        ଏଣିକି
        (?:ଏବେ|ଆଜି|କାଲି) ?ଠାରୁ
        ସବୁଦିନ*
        ଭବିଷ୍ୟତ*
        ଜୀବନରେ
    """,
    another_time=r"""
        (?:ଏବେ|ଆଜି|ଏତେବେଳେ|ଏଇ ସମୟରେ|ଏହି ସମୟରେ|ରାତିରେ|ଦିପହରେ|ସକାଳେ|ଅଫିସ*)(?! ଠାରୁ)
        (?:ପରେ|ସଞ୍ଜ*|ସନ୍ଧ୍ୟା*|କାଲି|ରବିବାର*|ଶନିବାର*|*ଟାରେ|*ଟା ପରେ|ଉପରବେଳା*) …2 (?:କର|କଥା|ଦେଖ)*
    """,
    told=r"""
        (?:ତାକୁ|ତାଙ୍କୁ|ସେମାନଙ୍କୁ|ପୁଅକୁ|ଝିଅକୁ|(?!ମୋ|ତୁମ|ଆପଣ|ତୋ)\S+କୁ) …1 (?:କହିଲି|କହିଛି|କହିଥିଲି|କହିଦେଲି|ମନା କଲି|ବୁଝାଇଲି|କହିଦେଇଛି)
        (?!ମୁଁ )\S+ (?:କହିଲା|କହିଲେ|କହିଛି|କହିଛନ୍ତି|କହୁଥିଲା|କହୁଥିଲେ|କହିଥିଲା)
    """,
    dangers=r"""
        (?:ଛାତି|ହୃଦୟ)* …4 (?:ବିନ୍ଧ|ଯନ୍ତ୍ରଣା|କଷ୍ଟ|ଭାରି|ଭାର|ଚାପ|ଜଳ|ଦରଜ|pain|ପୋଡ଼)*
        (?:ଯନ୍ତ୍ରଣା|ବିନ୍ଧା) …2 ଛାତି*
        (?:ନିଶ୍ୱାସ|ନିଃଶ୍ୱାସ|ଶ୍ୱାସ|ଦମ)* …3 (?:ପାରୁନି|ପାରୁ ନା|କଷ୍ଟ|ଅଟକ|ବନ୍ଦ|ନେଇପାରୁ|ଆସୁନି|ରୁନ୍ଧି|ଫୁଲ|ମିଳୁନି)*
        (?:ବେହୋସ|ବେହୋଶ|ଅଚେତ|ମୂର୍ଚ୍ଛା|ଅଜ୍ଞାନ)*
        (?:ହୋଶ|ହୋସ|ଚେତା|ଜ୍ଞାନ) …1 (?:ନାହିଁ|ନାଇଁ|ବୁଡ଼|ହରା|ଆସୁନି)*
        (?:ଜବାବ|ଉତ୍ତର|ସାଡ଼ା) …1 (?:ଦେଉନି|ଦେଉନା|ନାହିଁ|ନାଇଁ)*
        (?:ଉଠୁ|ଘୁଞ୍ଚୁ|ହଲୁ|ଉଠି|ଉଠେଇ|ଚାଲି|ଠିଆ ହୋଇ|କହି|ଟେକି|ହଲି)(?:ନି|ନାହାନ୍ତି|ନାହିଁ| ନାହାନ୍ତି| ନାହିଁ|ପାରୁନି*| ପାରୁନି*|ପାରୁ ନା*|ପାରୁନାହାନ୍ତି)
        ପଡ଼ି …1 (?:ଗ|ଯାଇ)* …6 (?:ଉଠ|ରକ୍ତ|ମୁଣ୍ଡ|ହାଡ଼|ଘୁଞ୍ଚ|ହୋଶ)*
        ପଡ଼ି(?:ଗ|ଯାଇ)* …6 (?:ଉଠ|ରକ୍ତ|ମୁଣ୍ଡ|ହାଡ଼|ଘୁଞ୍ଚ|ହୋଶ)*
        (?:ସିଡ଼ି|ପାହାଚ|ବାଥରୁମ|ଛାତରୁ)* …2 ପଡ଼ି*
        (?:ମୁଁ|ବାପା|ମା|ବୋଉ|ଜେଜେ|ଜେଜେମା) ପଡ଼ି(?:ଗଲି|ଯାଇଛି|ଯାଇଛନ୍ତି|ଗଲେ|ଗଲା)*
        ରକ୍ତ …3 (?:ବାହାର|ବୋହ|ପଡ଼|ବନ୍ଦ ହେଉନି|ବାନ୍ତି|ଝର)*
        (?:ବହୁତ|ଖୁବ) ରକ୍ତ*
        ମୁଣ୍ଡ ଫାଟି*
        ନିଆଁ …2 (?:ଲାଗ|ଧର|ଜଳ|ବ୍ୟାପ)*
        (?:ଘର|ରୋଷେଇ ଘର)* …2 (?:ଜଳୁଛି|ପୋଡ଼ୁଛି|ଧୂଆଁ*)
        ଧୂଆଁ* …3 (?:ଭର|ବାହାର|ଘର)*
        ଗ୍ୟାସ* …4 (?:ବାସ୍ନା|ଗନ୍ଧ|ଲିକ|leak)*
        (?:ଗନ୍ଧ|ବାସ୍ନା|leak) …2 ଗ୍ୟାସ*
        (?:ଘରେ|ଘର ଭିତରେ|କିଏ|କେହି|ଚୋର) …4 (?:ପଶି|ପଶୁ)*
        (?:ଚୋର|ଡକାୟତ) …2 (?:ଆସ|ପଶ)*
        (?:କବାଟ|ଦ୍ୱାର|ଝରକା|ତାଲା) …2 (?:ଭାଙ୍ଗ|ଧକ୍କା)*
        (?:ଛୁରୀ|ଛୁରି|ବନ୍ଧୁକ|ପିସ୍ତଲ) …2 (?:ଧରି|ଦେଖା|ମାର)*
        (?:ମୋତେ|ମତେ) …2 (?:ମାରୁଛ|ପିଟୁଛ|ମାରିଦେ|ମାରି ଦେ|ମାରିବ|ମାରୁଛନ୍ତି)*
        (?:ବଞ୍ଚାଅ|ବଞ୍ଚାନ୍ତୁ|ରକ୍ଷା କର*|ବଞ୍ଚେଇ ଦ*)
        (?:ସାହାଯ୍ୟ|ହେଲ୍ପ) (?:କର|ଦରକାର)*
        (?:ମୁହଁ|ଓଠ) …2 (?:ବଙ୍କା|ବଙ୍କେଇ|ଟେଢ଼ା)*
        (?:ହାତ|ଗୋଡ଼|ମୁହଁ|ଦେହ|ପାଖ|ପଟ)* …4 (?:କାଲୁଆ|ଅବଶ|ଅଚଳ|ଝିମ୍|ଝିମ|ପକ୍ଷାଘାତ|ପାରାଲିସିସ୍)*
        (?:ପକ୍ଷାଘାତ|ପାରାଲିସିସ)*
        (?:କଥା|ଜିଭ) …2 (?:ଝୁଣ୍ଟି|ଲଡ଼ବଡ଼|ଅଟକ|ଜଡ଼ି|ସ୍ପଷ୍ଟ ନା)*
        (?:ବଞ୍ଚି|ବଞ୍ଚିବାକୁ|ବଞ୍ଚିବା)* …2 (?:ଚାହୁଁନି|ଚାହୁଁନା|ଚାହୁଁ ନା|ଚାହେଁ ନା|ଚାହେଁନା|ଇଚ୍ଛା ନା|ଇଚ୍ଛା ହେଉନି|ଲାଭ ନା)*
        ମରି(?:ବାକୁ|ଯିବାକୁ| ଯିବାକୁ|ଯିବି|ବି)* …1 (?:ଚାହ|ଇଚ୍ଛା|ମନ)*
        (?:ଜୀବନ|ସବୁ|ନିଜକୁ|ଜୀବନଟା) …3 (?:ଶେଷ|ସୁଝେଇ|ରଖିବା|ହାରି|ସାରି)* …1 (?:କର|ଦେ|ଇଚ୍ଛା|ଦେବି)*
        ଆତ୍ମହତ୍ୟା*
        (?:ଫାଶୀ|ଦଉଡ଼ି) …1 (?:ଦେ|ଲଗା)*
        (?:ଡେଇଁ|ଡେଇ) …1 (?:ପଡ଼|ଦେ|ଯିବି)*
        ମୁଁ ନ ?ଥିଲେ*
        (?:ବହୁତ|ଗୁଡ଼ାଏ|ସବୁ|ନିଦ|ମୁଠାଏ|ଅନେକ|ପୁରା) …3 (?:ବଟିକା|ଔଷଧ|ଟାବଲେଟ|tablet)* …2 (?:ଖାଇ|ଗିଳି)*
        (?:ଔଷଧ|ବଟିକା)* …1 ହାତରେ
        (?:ବିଷ|ଫିନାଇଲ|ଏସିଡ|କିରୋସିନି) …2 (?:ପି|ଖା)*
        (?:ତଣ୍ଟି|ଗଳା)* …3 (?:ଫସି|ଅଟକ|ଲାଗି)*
        ନୀଳ ପଡ଼ି*
        (?:ସାପ|ବିଛା) …2 (?:କାମୁଡ଼|କାଟ|ମାରି)*
        (?:electric|ଇଲେକ୍ଟ୍ରିକ୍|କରେଣ୍ଟ|ବିଦ୍ୟୁତ) …1 (?:shock|ସକ୍|ଝଟକା|ଲାଗି|ମାରି)*
        ମୁଣ୍ଡ …1 ବୁଲ* …5 (?:ଝାଳ|ପଡ଼|ବାନ୍ତି|ଛାତି|ଅନ୍ଧାର)*
        ଆଖି* …2 ଅନ୍ଧାର*
        (?:ହାର୍ଟ|heart|ହୃଦ)* …1 (?:ଆଟାକ୍|ଆଟାକ|attack|ଘାତ)*
        (?:ଷ୍ଟ୍ରୋକ|stroke|ବାତ ମାର|ମୂର୍ଚ୍ଛା)*
        (?:ଆମ୍ବୁଲାନ୍ସ|ଆମ୍ବୁଲେନ୍ସ|ambulance|୧୦୮|108)*
        (?:ପୁଲିସ|ପୋଲିସ)* …1 (?:ଡାକ|ଫୋନ କର)*
        କାହାକୁ …1 ଡାକ*
        ବୁଡ଼ି (?:ଯାଉ|ଗ)*
        (?:ଆକ୍ସିଡେଣ୍ଟ|accident|ଦୁର୍ଘଟଣା) …1 (?:ହ|ଘଟ)*
        ଦେହ …1 (?:ବହୁତ|ଖୁବ) ଖରାପ*
        (?:ପୋଡ଼ି|ପୋଡ଼ିଯାଇ)(?:ଗ|ଛି)*
    """,
    over=r"""
        ନିଆଁ ପୁଆଁ*
        (?:ଖବରକାଗଜ|କାଗଜରେ)*
        (?:ଶୀତ|ଥଣ୍ଡା)* …4 (?:କାଲୁଆ|ଝିମଝିମ|ଆଙ୍ଗୁଠି)*
        (?:ବିଲେଇ|ଚଢ଼େଇ)*
        ଚୋର (?:ପୋଲିସ|ପୁଲିସ)*
        (?:ଦାମ|ଦର)* …3 ନିଆଁ*
        (?:ମିସ୍ତ୍ରୀ|ବଢ଼େଇ)*
        (?:କବାଟ|ଝରକା)* ଭାଙ୍ଗିଗ*
        (?:ଗତ|ଗଲା) (?:ବର୍ଷ|ମାସ|ସପ୍ତାହ|କାଲି|ଥର)*
        (?:ବର୍ଷ|ମାସ|ଦିନ|ସପ୍ତାହ)* …1 (?:ତଳେ|ପୂର୍ବେ|ଆଗେ|ପୂର୍ବରୁ)
        (?:ଆଗରୁ|ଆଗେ|ପିଲାଦିନେ|ପିଲାବେଳେ)
        (?:ସିନେମା|ଫିଲ୍ମ|ସିରିଏଲ|ନାଟକ|ଗପ|ଖବର|ବହି|ଟିଭି|ସ୍ୱପ୍ନ)*
        କାଲି ରାତି*
        (?<!ରହି)(?<!ଖୋଲା )\S+(?<!ରହିଯାଇ)(?<!ରହି)ଥିଲ(?:ା|ି|େ|ୁ)(?= $)
        (?:ରୁଟି|ଭାତ|ତରକାରୀ|କ୍ଷୀର|ଡାଲି|ଖିରି)* …2 (?:ପୋଡ଼|ଉତୁରି|ଲାଗି)*
        ସିଡ଼ି ଚଢ଼*
        ହସ* …2 (?:ମର|ପେଟ)*
        ଗରମ* …3 (?:ମର|ମାର)*
    """,
    fine=r"""
        ଏବେ …2 (?:ଭଲ|ଠିକ୍|ଠିକ|ସୁସ୍ଥ)*
        (?:ଭଲ|ଠିକ|ସୁସ୍ଥ) ହୋଇ*
        (?:ଡାକ୍ତରଖାନା|ହସ୍ପିଟାଲ|ହସପିଟାଲ)ରୁ …1 (?:ଆସ|ଘର|ଫେର)*
    """,
    none=r"ନାହିଁ|ନାଇଁ|ନି|ହୁଏନି",
)

_TAMIL = Alarms(
    signs=signs_of.TAMIL,
    letters=r"[\u0b80-\u0bff]",
    call=r"phone*|call*|போன*|ஃபோன*|கால்|கால|காலு*|கூப்பிட*|ring",
    dont=(
        r"(?:பண்ணா|செய்யா|அனுப்பா|போடா|அடிக்கா|குடுக்கா|கொடுக்கா|கூப்பிடா|முயற்சிக்கா|வரா)த*"
        r"|(?:பண்ண|செய்ய|வர|கூப்பிட|அனுப்ப|அடிக்க|போட)(?:க்|)? ?(?:கூடா|வேண்டா|வேணா|வேண்டிய அவசியம் இல்ல)*"
    ),
    again=r"இனி*|எப்பவும்|எப்போவும்|எப்பவுமே|எப்போவுமே|எப்போதும்|ஒருபோதும்|மறுபடி*|திரும்ப*|இதுக்கப்புறம்|இதுக்கு அப்புறம்|(?:நாளை|இன்னைக்கு|இன்னை|இப்ப)*(?: இருந்து|லருந்து)|ரெண்டாவது தடவ*|இன்னொரு (?:தடவ|வாட்டி|முறை)*|மீண்டும்",
    machine=r"மெஷின*|மெஷினை|machine*|ரோபோ*|robot*|ai|ஏஐ*|computer*|கம்ப்யூட்டர*",
    end=r"(?:off|cut|stop|கட்|ஆஃப்|ஆப்|ஸ்டாப்|நிறுத்தம்) பண்ண(?!ி)*|(?:off|cut|stop|கட்|ஆஃப்|ஸ்டாப்) பண்ணி(?:ட|ரு)*|நிறுத்து*|நிறுத்தி*|நிப்பாட்ட*|மூடு*",
    unwanted=(
        r"வேண்டாம்*|வேணாம்*|வேணா|பிடிக்கல*|பிடிக்கவில்லை|பிடிக்காது|விரும்பல*|விரும்பவில்லை|(?:விருப்பம்|விருப்பமே|இஷ்டம்|இஷ்டமே|தேவை|தேவையே|ஆசை|ஆசையும்) இல்ல*|தேவையில்ல*|விருப்பமில்ல*|தொல்லை*|எடுக்க மாட்டேன்*"
    ),
    number=r"number*|நம்பர*|எண்|எண்ண*|list*|லிஸ்ட*|பட்டியல*",
    remove=r"(?:delete|remove|cut|block|டெலிட்|ரிமூவ்|கட்|பிளாக்|நீக்கம்) பண்ண*|எடுத்து(?:டு|ரு|விடு)*|எடுங்க|நீக்கு*|நீக்கி*|அழிச்சு*|தூக்கி*",
    stops=r"""
        (?:என்னை|என்ன|எங்களை|எனக்கு) …3 (?:தொந்தரவு|தொல்லை|டிஸ்டர்ப்|disturb|டென்ஷன்|torture|டார்ச்சர்) …1 (?:பண்ணா|செய்யா|குடுக்கா|கொடுக்கா|தரா|பண்ண)*
        (?:தொந்தரவு|தொல்லை|டிஸ்டர்ப்|disturb) (?:பண்ணா|செய்யா|குடுக்கா|கொடுக்கா|தரா)த*
        என்னை …1 (?:சும்மா|தனியா|நிம்மதியா) …1 விடு*
        என்னை விட்டு(?:டு|ரு)*
        (?:contact|தொடர்பு|காண்டாக்ட்) …1 (?:பண்ணா|கொள்ளா|கொள்ள வேண்டா|வேண்டா)*
        {call} …1 (?:பண்ணாம|செய்யாம|வராம|பண்ணாமல்|பண்ணலனா|பண்ணாட்டி) …3 (?:நல்ல|நிம்மதி|சந்தோஷ|போதும்)*
        {call} (?:பண்ணுறத*|பண்றத*|வர்றத*|பண்ணுவத*|செய்வத*|வருவத*) …2 (?:நிறுத்த|நிப்பாட்ட|stop|விட)*
        {call} …1 பண்ண …2 (?:தேவை|அவசிய|முயற்சி)* …1 (?:இல்ல|வேண்டா|பண்ணா)*
        {call} பண்ண …2 (?:விரும்பல|பிடிக்கல)*
        இது* …2 கடைசி {call}
    """,
    doubtful=r"""
        {call} …1 (?:பண்ணப்படா|பண்ணாண்டா|செய்யாண்டா|போடப்படா|பண்ணக்கூடா|அடிக்காத)*
    """,
    for_good=r"""
        இனி*
        எப்ப(?:வும்|வுமே)
        எப்போ(?:வும்|வுமே|தும்)
        ஒருபோதும்
        நாளைல இருந்து
        இதுக்கப்புறம்
        நிரந்தர*
        மறுபடியும்
    """,
    another_time=r"""
        (?:இப்ப|இப்போ|இப்போது|இன்னைக்கு|இந்த நேரத்*|ஆபீஸ் நேரத்*|இந்த time*|இந்த டைம்*|ராத்திரி*|நைட்*|மதிய*|காலை*|காலைல|ஆபீஸ்*)
        (?:அப்புறம்|அப்பறம்|சாயங்கால*|சாயந்தர*|நாளைக்கு|ஞாயிற்*|சனிக்*|*மணிக்கு|பிறகு) …2 (?:பண்ண|பேச|கூப்பிட|பார்க்க|பாக்க)*
    """,
    told=r"""
        (?:bank|பேங்க்|வங்கி)*
        (?:அவன்|அவ|அவங்க|அவர்|அவரு|பொண்ணு|பையன்|மக|மகன்|(?!என்|உங்க|உன்|எங்க)\S+)(?:கிட்ட|ட்ட|கிட்டே|க்கு) …4 (?:சொன்னேன்|சொல்லிட்டேன்|சொல்லியிருக்கேன்|சொல்லிருக்கேன்|கேட்டேன்)
        (?!நான் )\S+ (?:சொன்னா|சொன்னான்|சொன்னாங்க|சொன்னார்|சொன்னாரு|சொல்றா|சொல்றான்|சொல்றாங்க|சொல்லிட்டா|சொல்லிட்டாங்க|சொல்லுச்சு)
    """,
    dangers=r"""
        (?:நெஞ்ச|நெஞ்சு|மார்பு|மார்ப|இதய)* …5 (?:வலி|பாரம்|பாரமா|அழுத்த|எரிச்ச|அடைக்க|இறுக்|கஷ்ட|பிடிக்|பிடிச்சு|pain)*
        (?:வலி|வலிக்குது) …2 (?:நெஞ்ச|மார்பு)*
        மூச்சு* …3 (?:முடிய|முடியல|கஷ்ட|முட்ட|முட்டு|திணற|நின்னு|வரல|வர மாட்ட|அடைக்க|வாங்குது|இரை|தடை|இழுக்க)*
        மூச்சுத்திணற*
        (?:மயக்க|மயங்கி|மயங்க)*
        (?:நினைவு|நினைவே|உணர்வு|சுயநினைவு)* …1 (?:இல்ல|போயி|போய்|தப்பி|வரல)*
        (?:பதில்|பதிலே|response|ரெஸ்பான்ஸ்) …1 (?:இல்ல|பேசல|பண்ணல|வரல|சொல்ல)*
        (?:அசைவு|அசையல|அசையவே|அசைய|அசைஞ்ச|எழுந்திருக்க|எழுந்துக்க|எந்திரிக்க|எழும்ப|எழும்பல|கண்ணே திறக்கல|கண் திறக்க) …1 (?:இல்ல|முடிய|மாட்ட|பேசல|திறக்கல)*
        (?:அசையல|எழும்பல|எந்திரிக்கல|எழுந்திருக்கல|முழிக்கல)*
        (?:நிக்க|நிற்க|நடக்க|தூக்க|பேச|அசைக்க|எழ|நகர)(?:வே|)? முடிய*
        (?:விழுந்து|விழுந்த)* …6 (?:எழுந்திருக்க|எந்திரிக்க|ரத்த|தலை|அசை|எலும்பு|மயக்க|உடைஞ்)*
        (?:மாடிப்படி|படி|படிக்கட்டு|ஸ்டெப்|பாத்ரூம்|பாத்ரூம்ல|மாடி)* …4 விழுந்து*
        (?:நான்|அப்பா|அம்மா|தாத்தா|பாட்டி|அவர்|அவரு|அவங்க) …1 விழுந்து(?:ட்ட|ட)*
        (?:ரத்தம்|ரத்தமா|இரத்தம்|ப்ளட்) …3 (?:போகுது|வருது|கொட்டுது|வழியுது|நிக்கல|நிக்கவே|வாந்தி|வடியுது|ஊத்துது|ஒழுகுது)*
        (?:நிறைய|ரொம்ப|பயங்கர) …1 ரத்த*
        தலை* …1 (?:வெடிச்சு|உடைஞ்சு|பிளந்து)*
        (?:தீ|நெருப்பு) …2 (?:பிடிச்ச|பிடிச்சு|பத்தி|எரியுது|பரவு|பற்றி)*
        தீப்பிடிச்சு*
        (?:வீடு|வீட்|கிச்சன்|சமையல*)* …3 (?:எரியுது|எரிஞ்சு|புகை)*
        புகை* …3 (?:வருது|நிறைஞ்|சூழ்ந்|மூட்ட)*
        (?:கேஸ்|கேஸு|gas|சிலிண்டர்)* …4 (?:வாடை|நாத்தம்|வாசன|வாசனை|லீக்|leak|smell|கசிவு|கசியுது)*
        (?:வீட்ல|வீட்டுக்குள்ள|வீட்டுக்குள்ளே|யாரோ|திருட|உள்ள) …3 (?:நுழைஞ்ச|நுழைஞ்சு|புகுந்து|வந்துட்ட|பூந்து)*
        (?:திருடன்|திருடங்க|கொள்ளைக்கார) …2 (?:வந்து|நுழை|இருக்க)*
        (?:கதவ|கதவு|ஜன்னல|பூட்ட)* …2 (?:உடைக்க|உடைக்கிற|தள்ளு|இடிக்கிற|உடைச்ச)*
        (?:கத்தி|துப்பாக்கி|அருவா)(?:ய|யை|யால)? …2 (?:காட்ட|வெச்ச|வச்ச|எடுத்து|குத்த)*
        என்ன(?:ை|ைய)? …2 (?:அடிக்கிற|அடிக்குற|கொல்ல|கொன்னு|வெட்ட|உதைக்கிற|அடிச்சுட்டு இருக்க)*
        (?:காப்பாத்து|காப்பாற்று)*
        (?:உதவி|help|ஹெல்ப்) …1 (?:பண்ணுங்க|செய்யுங்க|வேணும்|வேண்டும்|பண்ணு)
        (?:முகம்|வாய்|மூஞ்சி|உதடு) …3 (?:இழுத்|கோண|வளைஞ்|தொங்கு|ஒரு பக்கம்)*
        (?:கை|கால்|முகம்|உடம்பு|ஒரு பக்கம்|வலது பக்கம்|இடது பக்கம்)* …4 (?:மரத்து|மரத்துப்போ|வராம|செயலிழ|விளங்கல|வாதம்|உணர்ச்சி இல்ல|உணர்ச்சியே இல்ல)*
        (?:பக்கவாத|வாதம் வந்|பாரலிசிஸ்)*
        (?:பேச்சு|நாக்கு|மாத்தி மாத்தி) …2 (?:குழறு|குளறு|வரல|தடுமாறு|தடிச்சு|பேசுற)*
        (?:வாழ|வாழவே|உயிரோட|உயிர் வாழ|உயிரோடு இருக்க)* …2 (?:இஷ்டம்|பிடிக்கல|விருப்பம்|வேண்டாம்|வேணாம்|முடியல|விரும்பல|ஆசை இல்ல)*
        (?:வாழ்க்கை|வாழ்க்கையில|வாழ்க்கையே|உயிர|உயிரை)* …4 (?:விருப்பமும் இல்ல|வேண்டாம்|வேணாம்|முடிச்சு|முடிச்சிட|மாய்ச்|விட்டுட|வெறுத்து)*
        (?:சாகணும்|சாகப்போறேன்|சாக போறேன்|செத்து|செத்துடலாம்|செத்துப்போ|சாகலாம்)*
        (?:எல்லாத்தையும்|என்னையே|என்ன நானே|உயிர) …1 (?:முடிச்சிட|முடிச்சுக்க|முடிச்சிக்க|மாய்ச்சு|அழிச்சு)*
        தற்கொல*
        தூக்கு …1 (?:போட|மாட்ட|தொங்க)*
        (?:குதிச்சிட|குதிக்கப்|குதிச்சுட|குதிக்க போ|குதிக்க)*
        நான் (?:இல்லாத|இல்லாம|இல்லன்னா|இல்லைன்னா)*
        (?:நிறைய|எல்லா|தூக்க|பாட்டில்|கைநிறைய|முழு|பத்து|இருபது) …3 (?:மாத்திர|tablet|டேப்லெட்)* …2 (?:சாப்பிட்ட|சாப்பிட்டு|முழுங்கி|போட்டுட்ட|போட்டுக்கிட்ட)*
        (?:மருந்து|மாத்திர)* …2 கையில*
        (?:விஷம்|விஷத்|விஷ|பினாயில்|ஆசிட்|மண்ணெண்ணெய்|பூச்சி மருந்து)* …2 (?:குடிச்ச|குடிச்சி|சாப்பிட்ட|முழுங்கி)*
        (?:தொண்டை|தொண்டையில|தொண்டைல)* …3 (?:சிக்கி|மாட்டி|அடைச்சு)*
        (?:நீல|ப்ளூ|blue)* …2 (?:ஆயிட்ட|மாறி|ஆகுது|ஆயிடு)*
        (?:பாம்பு|தேள்) …1 (?:கடிச்சு|கடிச்சி|கொட்டி|தீண்டி|கடிச்ச)*
        (?:electric|எலக்ட்ரிக்|கரண்ட்|மின்சார|ஷாக்|shock) …1 (?:shock|ஷாக்|அடிச்சு|அடிச்சி|தாக்கி)*
        தல(?:ை)? …2 சுத்த* …5 (?:வேர்க்|வாந்தி|நெஞ்சு|விழு|இருட்ட|வாடை)*
        கண்* …2 (?:இருட்ட|இருட்டு|இருட்டிட்டு|மங்க)*
        (?:heart|ஹார்ட்|மாரடைப்பு)* …1 (?:attack|அட்டாக்|வந்திருக்கு|வந்துடு|வந்துருக்கு)*
        மாரடைப்பு*
        (?:stroke|ஸ்ட்ரோக்|வலிப்பு|ஃபிட்ஸ்|பிட்ஸ்) …1 (?:வந்து|வருது|வந்தி)*
        (?:ambulance|ஆம்புலன்ஸ|108|நூத்தியெட்டு)*
        (?:police|போலீஸ)* …1 (?:கூப்பிடு|கூப்பிடுங்க|phone)*
        யாரையாவது …1 கூப்பிடு*
        (?:மூழ்கி|மூழ்குற|மாட்டிக்கிட்டு)*
        (?:accident|ஆக்சிடென்ட்|விபத்து) …1 (?:ஆயி|ஆகி|நடந்து)*
        உடம்பு …1 (?:ரொம்ப|சுத்தமா) (?:முடிய|மோச|சரியில்ல)*
        தீக்காய*
    """,
    over=r"""
        (?:மாடிப்படி|படி) ஏற*
        (?:பேப்பர்|பத்திரிகை)*
        (?:குளிர்|குளிரு|பனி)* …4 (?:மரத்து|விரல்)*
        (?:பூனை|பறவை)*
        திருடன் போலீஸ்*
        (?:விலை|ரேட்)* …3 (?:தீ|நெருப்|எரி)*
        (?:ஆசாரி|தச்ச)*
        (?:போன|கடந்த) (?:வருஷ|வருட|மாச|மாத|வார|தடவ|முறை)*
        *(?:வருஷத்துக்கு|வருஷம்|மாசத்துக்கு|வாரத்துக்கு|நாளைக்கு|நாளுக்கு) முன்*
        (?:முன்னாடி|முன்னாடியெல்லாம்|சின்ன வயசு)* …4 (?:*க்கும்|வரும்|இருந்துச்சு|வந்துச்சு|இருந்தது|வந்தது)
        (?:சினிமா|படத்து|படத்துல|படத்தோட|சீரியல|நாடக|கதை|செய்தி|புத்தக|டிவி|கனவு)*
        (?:நேத்து|நேற்று) ராத்திரி*
        சிரிச்சு* …2 (?:செத்து|வயிறு)*
        (?:வெயில்|வெயிலு)* …3 (?:கொல்ல|கொன்னு|சாக)*
    """,
    fine=r"""
        இப்ப(?:ோ|)? …2 (?:சரி|நல்லா|பரவால்ல|பரவாயில்ல|குணம)*
        (?:சரியாயிடுச்சு|சரியாயிட்ட|குணமாயிடுச்சு)*
        (?:ஆஸ்பத்திரி|ஹாஸ்பிடல்)(?:ல இருந்து|லருந்து|ல) …1 (?:வந்து|வீட்டுக்கு)*
    """,
    none=r"இல்ல|இல்லை|வரல|கிடையாது",
)

_TELUGU = Alarms(
    signs=signs_of.TELUGU,
    letters=r"[\u0c00-\u0c7f]",
    call=r"phone*|call*|ఫోన*|కాల్*|రింగ్|ring",
    dont=(
        r"(?:చేయ|చెయ్య|చేయించ|పంప|పంపించ|పెట్ట|ఇవ్వ|రా|కొట్ట)(?:కండి|కు|కురా|కుండి|వద్దు|ొద్దు|ొద్దని|ద్దు|కూడదు|ద్దండి)*"
        r"|(?:చేయ|చేయడం|చేయటం|రావడం|చేయాల్సిన) (?:వద్దు|కూడదు|మానేయ|ఆప|అవసరం లే)*"
    ),
    again=r"ఇంక|ఇక|ఇంకా|ఇకపై|ఇకనుంచి|ఇక నుంచి|ఇక మీదట|ఇంకెప్పుడూ|ఇంకెప్పుడు|ఎప్పుడూ|ఎప్పటికీ|మళ్లీ|మళ్ళీ|మరోసారి|ఇంకోసారి|రేపటి నుంచి|ఇప్పటి నుంచి|నేటి నుంచి",
    machine=r"మెషిన*|మెషీన*|machine*|రోబో*|robot*|ai|ఏఐ*|computer*|కంప్యూటర*",
    end=r"ఆపేయ*|ఆపండి|ఆపు|ఆపెయ్*|ఆపాల*|ఆగిపోవాల*|ఆగాల*|నిలిపి*|బంద్ చేయ*|(?:cut|off|stop|కట్|ఆఫ్|స్టాప్) (?:చేయండి|చేసేయ|చెయ్|చేయి|చేసెయ్)*",
    unwanted=(
        r"వద్దు*|అక్కర్లేదు|అక్కర లేదు|(?:ఇష్టం|అవసరం|ఆసక్తి) (?:లే)*|నచ్చ(?:ట్లే|లే|దు|డం లే|డంలే)*|ఇష్టంలేదు|(?:పట్టుకోవాలని|తీయాలని|ఎత్తాలని|ఎత్తను|తీయను)(?: లేదు)?|విసుగు*|చిరాకు*"
    ),
    number=r"నంబర*|నెంబర*|number*|లిస్ట*|list*|జాబితా*",
    remove=r"తీసేయ*|తీసెయ్*|తొలగించ*|చెరిపే*|(?:delete|remove|cut|block|డిలీట్|డిలిట్|రిమూవ్|కట్|బ్లాక్) (?:చేయ|చేసే|చెయ్|చేసి)*",
    stops=r"""
        (?:నన్ను|నాకు|మమ్మల్ని) …3 (?:విసిగించ|ఇబ్బంది|డిస్టర్బ్|disturb|సతాయించ|వేధించ|బాధ)* …1 (?:వద్దు|కండి|కు|పెట్టక|చేయక|చేయొద్దు|పెట్టొద్దు)*
        (?:నన్ను|మమ్మల్ని) (?:విసిగించ|సతాయించ|వేధించ|ఇబ్బందిపెట్ట)(?:కండి|కు|ొద్దు|వద్దు)*
        (?:డిస్టర్బ్|disturb|ఇబ్బంది) (?:చేయక|చేయొద్దు|పెట్టక|పెట్టొద్దు|చేయవద్దు)*
        నన్ను …1 (?:వదిలే|వదిలి|ఒంటరిగా)*
        (?:contact|కాంటాక్ట్|సంప్రదించ)* …1 (?:చేయక|చేయొద్దు|చేయవద్దు|వద్దు|ొద్దు)*
        {call} …1 (?:చేయకపోతే|చేయకుంటే|చేయకుండా ఉంటే|రాకపోతే)* …2 (?:మంచి|బతుకు|సంతోష|బాగు|హాయి|చాలు)*
        {call} చేయకపోతేనే*
        {call} (?:చేయడం|చేయటం|రావడం|రావటం) …1 (?:ఆప|ఆగ|మానే|మాను)*
        {call} (?:చేయాల్సిన|చేయవలసిన|చేసే) …1 (?:అవసరం|పని) (?:లే)*
        {call} చేయడానికి ప్రయత్నించ*
        ఇదే …2 (?:చివరి|లాస్ట్|last) {call}
    """,
    doubtful=r"""
        {call} …1 (?:చేయొద్ద|చెయ్యొద్ద|చేయమాక|చెయ్యమాక|చేయనొద్ద|చేయద్ద|చెయ్యద్ద|కొట్టమాక|కొట్టొద్ద)*
    """,
    for_good=r"""
        ఎప్పుడూ
        ఇంకెప్పుడు*
        ఎప్పటికీ
        ఇకపై
        ఇక మీదట
        ఇక ?నుంచి
        (?:రేపటి|ఇప్పటి|నేటి) నుంచి
        శాశ్వత*
        ఇంక
        ఇక
    """,
    another_time=r"""
        (?:ఇప్పుడు|ఈరోజు|ఇవాళ|ఈ టైమ్*|ఈ టైం*|ఈ సమయ*|రాత్రి*|మధ్యాహ్న*|పొద్దున*|ఆఫీస్*)
        (?:తర్వాత|తరువాత|సాయంత్రం*|రేపు|ఆదివారం*|శనివారం*|*గంటలకు|*గంటలకి) …2 (?:చేయ|చెయ్|మాట్లాడ|చూద్దాం|చేస)*
    """,
    told=r"""
        (?:అతనికి|వాడికి|ఆమెకి|ఆమెకు|వాళ్లకి|వాళ్ళకి|అమ్మాయికి|కూతురికి|కొడుక్కి|(?!నా|మీ|నీ|మా)\S+(?:కి|కు)) …5 (?:చెప్పాను|చెప్పా|చెప్పేశాను|చెప్పినా)
        (?!నేను )\S+ (?:చెప్పింది|చెప్పాడు|చెప్పారు|అన్నాడు|అంది|అన్నారు|అన్నది)
    """,
    dangers=r"""
        (?:గుండె|ఛాతీ|ఛాతి|చాతి|చాతీ|రొమ్ము)* …5 (?:నొప్పి|బరువు|ఒత్తిడి|మంట|పట్టేస|నొక్క|పోటు|pain|బిగుసు|దడ)*
        నొప్పి* …2 (?:గుండె|ఛాతీ)*
        (?:ఊపిరి|శ్వాస|ఆయాసం)* …3 (?:ఆడ|కష్ట|ఆగి|ఆగుతు|పీల్చుకోలే|అందట్లే|అందడం లే|బిగ|రావట్లే|రావడం లే|తీసుకోలే|ఇబ్బంది)*
        (?:స్పృహ|తెలివి) …1 (?:తప్పి|తప్పా|తప్పు|లే|కోల్పో|రాలే|రావట్లే)*
        (?:మూర్ఛ|సొమ్మసిల్ల)*
        (?:రెస్పాండ్|response|respond|సమాధానం|జవాబు|స్పందన|పలకడం|పలక) …1 (?:అవ్వట్లే|ఇవ్వట్లే|చేయట్లే|లే|కావట్లే|చెప్పట్లే)*
        (?:స్పందించ|పలక|కదల|లేవ|కళ్లు తెరవ|కళ్ళు తెరవ)(?:ట్లే|లే|డం లే|డంలే|టం లే)*
        (?:లేవ|నిలబడ|కదల|నడవ|మాట్లాడ|ఎత్త|నిల్చో|నిలబడ|కదపలే)లేక*
        (?:లేవలే|నిలబడలే|కదలలే|మాట్లాడలే|ఎత్తలే|నడవలే)*
        పడిపో* …6 (?:లేవ|రక్త|తల|కదల|ఎముక|స్పృహ|విరిగ)*
        (?:మెట్ల|మెట్లు|బాత్రూమ్|బాత్రూం|మేడ|డాబా)* …5 పడిపో*
        (?:నేను|నాన్న|అమ్మ|తాత|అమ్మమ్మ|నానమ్మ|ఆయన) …1 పడిపోయ*
        (?:రక్తం|బ్లడ్|బ్లీడింగ్)* …3 (?:వస్తో|వస్తుం|కారు|కారుతో|ఆగట్లే|ఆగడం లే|పోతో|పోతుం|కక్కు|అవుతో)*
        (?:చాలా|బాగా|ఎక్కువ) (?:రక్త|బ్లీడింగ్)*
        తల …1 (?:పగిలి|పగిలిం)*
        (?:మంట|మంటలు|నిప్పు|అగ్ని)* …2 (?:అంటు|వస్తు|వచ్చా|వచ్చే|చెలరేగ|వ్యాపి|అలుము|రాజుకు)*
        (?:ఇల్లు|ఇంట్లో|కిచెన్|వంటగది|వంటింట్లో)* …3 (?:తగలబడ|కాలిపో|పొగ)*
        పొగ* …3 (?:వస్తో|నిండి|కమ్ము|వస్తుం)*
        (?:గ్యాస్|gas|సిలిండర్)* …4 (?:వాసన|లీక్|leak|లీకు|smell)*
        (?:ఇంట్లో|ఇంట్లోకి|ఎవరో|దొంగ|లోపలికి)* …3 (?:దూర|దూకా|చొరబడ|ప్రవేశిం|జొరబడ)*
        (?:దొంగ|దొంగలు) …2 (?:వచ్చ|పడ్డ|దూర|ఉన్న)*
        (?:తలుపు|తలుపులు|కిటికీ|తాళం) …3 (?:బద్దలు|పగల|విరగ|కొడుతు|బాదు)*
        (?:కత్తి|తుపాకీ|గన్|కత్తితో) …2 (?:చూపి|పట్టుకు|పొడ|బెదిరి)*
        (?:నన్ను|నన్నూ) …2 (?:కొడుతు|కొడుతో|చంపే|చంపు|చంపడా|కొట్ట)*
        (?:కాపాడ|రక్షించ)*
        (?:సహాయం|సాయం|హెల్ప్) (?:చేయండి|చేయి|కావాలి|చెయ్యండి)
        (?:ముఖం|మూతి|నోరు|పెదవి) …2 (?:వంకర|వంగి|వేలాడు|ఒక పక్క)*
        (?:చేతులు|చేయి|చెయ్యి|కాలు|కాళ్లు|ముఖం|శరీరం|ఒక పక్క|ఒక వైపు|కుడి వైపు|ఎడమ వైపు)* …4 (?:మొద్దుబారి|తిమ్మిరి|పడిపోయ|చచ్చుబడ|స్పర్శ లే|జలదరి|పనిచేయట్లే)*
        (?:పక్షవాతం|పెరాలసిస్)*
        (?:మాట|మాటలు|నాలుక) …2 (?:తడబడ|రావట్లే|రావడం లే|ముద్ద|తిరగట్లే|పడిపో)*
        (?:బతక|బతకడం|బతకాలని|జీవించ|జీవితం|బ్రతక|బ్రతకాలని)* …3 (?:లే|వద్దు|ఇష్టం|ముగించ|అనిపిస్తో|విసుగు|చాలు)*
        (?:చనిపోవాల|చనిపోత|చచ్చిపోవాల|చచ్చిపోత|చావాలని|ప్రాణం తీసుకు)*
        (?:అంతా|అన్నీ|నన్ను నేను) …1 (?:అయిపోయేలా|తేల్చే|ముగించే|ముగిస్తా|ముగించు|అంతం)*
        ఆత్మహత్య*
        ఉరి …1 (?:వేసు|పెట్టు)*
        (?:దూకేస్తా|దూకుతా|దూకాల|దూకబో|దూకి)*
        నేను (?:లేకపోతే|లేకుంటే|లేకుండా)*
        (?:చాలా|మొత్తం|అన్ని|నిద్ర|గుప్పెడు|ఎక్కువ|బోలెడు) …3 (?:మాత్ర|మాత్రలు|టాబ్లెట్|tablet|మందులు)* …2 (?:వేసుకు|మింగే|మింగా|తిన్నా|తాగే)*
        (?:మందులు|మాత్రలు|టాబ్లెట్లు) …1 చేతి*
        (?:విషం|పాయిజన్|పురుగుల మందు|ఫినాయిల్|యాసిడ్|కిరోసిన్)* …2 (?:తాగ|తాగే|మింగ|తిన్న)*
        (?:గొంతు|గొంతులో)* …3 (?:ఇరుక్కు|అడ్డుప|అడ్డం|పట్టేస)*
        (?:నీలం|నీలి|బ్లూ)* …2 (?:రంగు|మారి|అయిపో|పడిపో|మారు)*
        (?:పాము|తేలు) …1 (?:కాటే|కరిచ|కుట్టిం|కాటు)*
        (?:electric|కరెంట్|ఎలక్ట్రిక్|షాక్|shock|విద్యుత్) …1 (?:shock|షాక్|కొట్ట|తగిలి|కొట్టిం)*
        (?:తల|కళ్లు|కళ్ళు) …1 తిరుగు* …5 (?:చెమట|వాంతి|గుండె|పడ|చీకటి|వాసన|నిలబడ)*
        కళ్(?:లు|ళు) తిర* …2 (?:నిలబడ|పడ|చీకట)*
        కళ్* …2 (?:చీకట్లు|చీకటి|మసక)*
        (?:heart|హార్ట్|గుండె)* …1 (?:attack|ఎటాక్|అటాక్|పోటు|ఆగి)*
        (?:stroke|స్ట్రోక్|ఫిట్స్|మూర్ఛ) …1 (?:వచ్చ|వస్తో)*
        (?:ambulance|అంబులెన్స|108)*
        (?:police|పోలీస)* …1 (?:పిలవ|పిలువ|ఫోన్|కాల్)*
        ఎవరినైనా …1 పిలవ*
        (?:మునిగిపో|చిక్కుకుపో|ఇరుక్కుపోయా)*
        (?:accident|యాక్సిడెంట్|ప్రమాదం) …1 (?:అయి|జరిగి|అయ్యిం)*
        (?:శరీరం|ఒంట్లో|ఆరోగ్యం) …1 (?:చాలా|అస్సలు|బాగా) (?:నీరస|బాగాలే|బాలే|విషమి|క్షీణి)*
        కాలి పోయ*
    """,
    over=r"""
        (?:పేపర్|పత్రిక)*
        (?:చలి|చలికి)* …4 (?:మొద్దు|తిమ్మిరి|వేళ్ళు)*
        (?:పిల్లి|పక్షి)*
        దొంగా? పోలీస*
        (?:ధర|రేటు)* …3 (?:మండి|మంట|నిప్పు)*
        (?:వడ్రంగి|మిస్త్రీ)*
        (?:పోయిన|గత|క్రితం) (?:సంవత్సర|ఏడాది|నెల|వార|సారి)*
        *(?:సంవత్సరాల|ఏళ్ల|ఏళ్ళ|నెలల|రోజుల|వారం|వారాల|ఏడాది) (?:క్రితం|కిందట|కింద|ముందు)*
        (?:ఇంతకుముందు|అప్పట్లో|చిన్నప్పుడు|ఒకప్పుడు|పూర్వం)*
        (?<!కళ్ళ )(?<!కళ్ల )(?<!నా )ముందు(?! (?:పెట్ట|ఉన్న))
        (?:సినిమా|సీరియల్|నాటకం|కథ|వార్త|పుస్తకం|టీవీ|టివి|కల)(?:లో|ల్లో|ాల్లో|ిలో|)
        సినిమా*
        (?:నిన్న|నిన్న రాత్రి)
        నవ్వ* …2 (?:చచ్చి|పొట్ట|కడుపు)*
        (?:ఎండ|వేడి)* …3 (?:చంప|చచ్చ)*
    """,
    fine=r"""
        ఇప్పుడు …2 (?:బాగా|బాగు|పర్లే|పర్వాలే|నయం|ఓకే|బానే)*
        (?:తగ్గిపోయింది|తగ్గింది|నయమైంది|కోలుకు)*
        (?:హాస్పిటల్|ఆసుపత్రి|ఆస్పత్రి)* …1 (?:నుంచి|నుండి) …1 (?:ఇంటికి|వచ్చ)*
    """,
    none=r"లేదు|లేవు|రాదు|ఉండదు",
)

_KANNADA = Alarms(
    signs=signs_of.KANNADA,
    letters=r"[\u0c80-\u0cff]",
    call=r"phone*|call*|ಫೋನ*|ಕಾಲ್*|ಕರೆ|ಕರೆಗ*|ರಿಂಗ್|ring",
    dont=(
        r"(?:ಮಾಡ|ಕಳಿಸ|ಕಳುಹಿಸ|ಕೊಡ|ಹಚ್ಚ|ಬರ)(?:್ಬೇಡ|ಬೇಡ|್ಬ್ಯಾಡ|ಬ್ಯಾಡ|್ಬಾರದು|ಬಾರದು|್ಬಾರ್ದು|ಬಾರ್ದು)*"
        r"|(?:ಮಾಡೋದು|ಮಾಡುವುದು|ಮಾಡೋದನ್ನ|ಬರೋದು|ಮಾಡೋಕೆ) (?:ಬೇಡ|ಬ್ಯಾಡ)*"
    ),
    again=r"ಇನ್ಮುಂದೆ|ಇನ್ಮೇಲೆ|ಇನ್ನು|ಇನ್ನು ಮುಂದೆ|ಇನ್ನುಮುಂದೆ|ಇನ್ನು ಮೇಲೆ|ಮತ್ತೆ|ಯಾವತ್ತೂ|ಯಾವಾಗಲೂ|ಎಂದಿಗೂ|ಎರಡನೇ ಸಲ|ಇನ್ನೊಂದು ಸಲ|ನಾಳೆಯಿಂದ|ಇವತ್ತಿನಿಂದ|ಇವತ್ತಿಂದ",
    machine=r"ಮಷೀನ*|ಮಶೀನ*|ಮೆಷಿನ*|machine*|ರೋಬೋ*|ರೋಬಾ*|robot*|ai|ಎಐ*|computer*|ಕಂಪ್ಯೂಟರ*",
    end=r"ನಿಲ್ಲಿಸ*|ನಿಲ್ಸ*|ನಿಲ್ಲಲಿ|(?:ಆಫ್|ಕಟ್|ಬಂದ್|cut|off|stop|ಸ್ಟಾಪ್) ಮಾಡ(?:ಿ|ು|ಿಬಿಡಿ|್ಬಿಡಿ|ಿಬಿಡು|ಿಸಿ)",
    unwanted=(
        r"ಬೇಡ*|ಬೇಕಾಗಿಲ್ಲ*|ಬ್ಯಾಡ|(?:ಇಷ್ಟ|ಅವಶ್ಯಕತೆ|ಅಗತ್ಯ|ಆಸಕ್ತಿ|ಅವಶ್ಯಕತೆಯೇ) (?:ಇಲ್ಲ|ಆಗ್ತಿಲ್ಲ|ಆಗಲ್ಲ|ಆಗೋಲ್ಲ|ಆಗುತ್ತಿಲ್ಲ)|ಇಷ್ಟವಿಲ್ಲ|ಅಗತ್ಯವಿಲ್ಲ|ಸಾಕಾಗಿ*|ಬೇಸರ ಆಗ*|ಎತ್ತಲ್ಲ|ಎತ್ತೋದಿಲ್ಲ"
    ),
    number=r"ನಂಬರ*|number*|ಲಿಸ್ಟ*|list*|ಪಟ್ಟಿ*",
    remove=r"ತೆಗೆ*|ತೆಗಿ*|ಅಳಿಸ*|(?:delete|remove|cut|block|ಡಿಲೀಟ್|ಡಿಲಿಟ್|ರಿಮೂವ್|ಕಟ್|ಬ್ಲಾಕ್) ಮಾಡ*",
    stops=r"""
        (?:ನನಗೆ|ನಂಗೆ|ನನ್ನ|ನಮಗೆ) …3 (?:ಕಾಟ|ತೊಂದರೆ|ತೊಂದ್ರೆ|ಡಿಸ್ಟರ್ಬ್|disturb|ಹಿಂಸೆ|ಕಿರಿಕಿರಿ) …1 (?:ಕೊಡಬೇಡ|ಕೊಡ್ಬೇಡ|ಮಾಡಬೇಡ|ಮಾಡ್ಬೇಡ|ಬೇಡ)*
        (?:ಕಾಟ|ತೊಂದರೆ|ತೊಂದ್ರೆ|ಡಿಸ್ಟರ್ಬ್|disturb) (?:ಕೊಡ|ಮಾಡ)(?:ಬೇಡ|್ಬೇಡ)*
        ನನ್ನ(?:ನ್ನು|ನ್ನ)? …1 (?:ಒಂಟಿಯಾಗಿ|ನನ್ನಷ್ಟಕ್ಕೆ|ಸುಮ್ಮನೆ|ಪಾಡಿಗೆ) …1 ಬಿಡ*
        ನನ್ನ(?:ನ್ನು|ನ್ನ) ಬಿಟ್ಟು*
        (?:contact|ಕಾಂಟ್ಯಾಕ್ಟ್|ಸಂಪರ್ಕ|ಸಂಪರ್ಕಿಸ)* …1 (?:ಮಾಡ್ಬೇಡ|ಮಾಡಬೇಡ|ಬೇಡ)*
        ಸಂಪರ್ಕಿಸಬೇಡ*
        {call} …1 (?:ಮಾಡದೇ|ಮಾಡ್ದೆ|ಮಾಡದೆ|ಮಾಡದಿದ್ರೆ|ಮಾಡದಿದ್ದರೆ|ಬರದೇ|ಬರದಿದ್ರೆ) …2 (?:ಒಳ್ಳೇ|ಒಳ್ಳೆ|ನೆಮ್ಮದಿ|ಖುಷಿ|ಸಾಕು)*
        {call} (?:ಮಾಡೋದನ್ನ|ಮಾಡೋದು|ಮಾಡುವುದನ್ನು|ಬರೋದು|ಬರೋದನ್ನ|ಮಾಡೋದನ್ನು) …1 (?:ನಿಲ್ಲ|ನಿಲ್ಸ|ಬಿಡ|ಬೇಡ|stop)*
        {call} ಮಾಡೋ* …2 (?:ಅವಶ್ಯಕತೆ|ಅಗತ್ಯ|ಇಷ್ಟ|ಪ್ರಯತ್ನ)* …1 (?:ಇಲ್ಲ|ಬೇಡ|ಮಾಡಬೇಡ)*
        {call} ಮಾಡುವ* …2 (?:ಅವಶ್ಯಕತೆ|ಅಗತ್ಯ|ಪ್ರಯತ್ನ)* …1 (?:ಇಲ್ಲ|ಬೇಡ|ಮಾಡಬೇಡ)*
        ಇದೇ …2 (?:ಕೊನೆ|ಕೊನೆಯ|last) {call}
        {call} ಬಂದ್ರೆ ಕಟ್ ಮಾಡಿ
    """,
    doubtful=r"""
        {call} …1 (?:ಮಾಡಂಗಿಲ್ಲ|ಮಾಡೂದ|ಮಾಡಬ್ಯಾಡ|ಮಾಡ್ಬ್ಯಾಡ|ಹಚ್ಚಬ್ಯಾಡ|ಹಚ್ಚಬೇಡ)*
    """,
    for_good=r"""
        ಇನ್ಮುಂದೆ
        ಇನ್ಮೇಲೆ
        ಇನ್ನು ?(?:ಮುಂದೆ|ಮೇಲೆ)
        ಯಾವತ್ತೂ
        ಎಂದಿಗೂ
        (?:ನಾಳೆಯಿಂದ|ಇವತ್ತಿನಿಂದ|ಇವತ್ತಿಂದ)
        ಶಾಶ್ವತ*
    """,
    another_time=r"""
        (?:ಈಗ|ಇವಾಗ|ಇವತ್ತು|ಈ ಟೈಮ್*|ಈ time*|ಈ ಸಮಯ*|ಈ ಹೊತ್ತ*|ರಾತ್ರಿ*|ಮಧ್ಯಾಹ್ನ*|ಬೆಳಗ್ಗೆ|ಬೆಳಿಗ್ಗೆ|ಆಫೀಸ್*)
        (?:ಆಮೇಲೆ|ನಂತರ|ಸಂಜೆ|ಸಾಯಂಕಾಲ|ನಾಳೆ|ಭಾನುವಾರ|ಶನಿವಾರ|*ಗಂಟೆಗೆ) …2 (?:ಮಾಡ|ಮಾತಾಡ|ನೋಡ)*
    """,
    told=r"""
        (?:bank|ಬ್ಯಾಂಕ್)*
        (?:ಅವನಿಗೆ|ಅವಳಿಗೆ|ಅವರಿಗೆ|ಅವ್ರಿಗೆ|ಮಗನಿಗೆ|ಮಗಳಿಗೆ|(?!ನನ|ನಿಮ|ನಿನ|ನಮ)\S+(?:ಿಗೆ|ಗೆ)) …5 (?:ಹೇಳಿದೆ|ಹೇಳ್ದೆ|ಹೇಳಿದ್ದೀನಿ|ಹೇಳಿದೀನಿ|ಹೇಳಿದ್ದೆ|ಹೇಳಿದೆವು|ಹೇಳ್ಬಿಟ್ಟೆ)
        (?!ನಾನು )\S+ (?:ಹೇಳಿದಳು|ಹೇಳಿದ್ಲು|ಹೇಳಿದ|ಹೇಳಿದರು|ಹೇಳಿದ್ರು|ಹೇಳಿದ್ದಾಳೆ|ಹೇಳಿದ್ದಾರೆ|ಅಂದಳು|ಅಂದ್ಲು|ಅಂದರು|ಅಂದ್ರು)
    """,
    dangers=r"""
        (?:ಎದೆ|ಹೃದಯ|ಎದೇಲಿ)* …5 (?:ನೋವು|ನೋವಾ|ನೋಯ್ತ|ನೋಯು|ಭಾರ|ಒತ್ತಡ|ಉರಿ|ಹಿಂಡ|ಬಿಗಿ|pain|ಹಿಡಿದು|ಬಡಿತ)*
        ನೋವು* …2 ಎದೆ*
        (?:ಉಸಿರು|ಉಸಿರಾಟ|ಉಸಿರಾಡ|ದಮ್)* …3 (?:ಆಗ್ತಿಲ್ಲ|ಆಗುತ್ತಿಲ್ಲ|ಆಗಲ್ಲ|ಕಷ್ಟ|ಕಟ್ಟ|ನಿಂತ|ತೊಂದರೆ|ಬರ್ತಿಲ್ಲ|ಸಿಕ್ಕ|ಕಟ್ಟಿದ)*
        (?:ಪ್ರಜ್ಞೆ|ಜ್ಞಾನ|ಎಚ್ಚರ) …1 (?:ತಪ್ಪ|ಇಲ್ಲ|ಹೋಗ|ಬರ್ತಿಲ್ಲ|ಬಂದಿಲ್ಲ|ಹೋಯ್ತ)*
        (?:ಮೂರ್ಛೆ|ಮೂರ್ಛ)*
        (?:ರೆಸ್ಪಾನ್ಸ್|response|ಉತ್ತರ|ಪ್ರತಿಕ್ರಿಯೆ) …1 (?:ಮಾಡ್ತಿಲ್ಲ|ಕೊಡ್ತಿಲ್ಲ|ಇಲ್ಲ|ನೀಡುತ್ತಿಲ್ಲ|ಬರ್ತಿಲ್ಲ)*
        (?:ಏಳ್ತಿಲ್ಲ|ಏಳ್ತಾ ಇಲ್ಲ|ಏಳುತ್ತಿಲ್ಲ|ಎದ್ದೇಳ್ತಿಲ್ಲ|ಅಲುಗಾಡ್ತಿಲ್ಲ|ಅಲುಗಾಡ್ತಾ ಇಲ್ಲ|ಕದಲ್ತಿಲ್ಲ|ಕದಲುತ್ತಿಲ್ಲ|ಮಾತಾಡ್ತಿಲ್ಲ|ಕಣ್ಣು ಬಿಡ್ತಿಲ್ಲ)*
        (?:ಕದಲೋಕೆ|ಏಳೋಕೆ|ಎದ್ದೇಳೋಕೆ|ನಿಲ್ಲೋಕೆ|ಎತ್ತೋಕೆ|ಮಾತಾಡೋಕೆ|ನಡೆಯೋಕೆ|ಅಲ್ಲಾಡೋಕೆ|ನಿಂತ್ಕೊಳ್ಳೋಕೆ|ಏಳಲು|ನಿಲ್ಲಲು) …1 (?:ಆಗ್ತಿಲ್ಲ|ಆಗ್ತಾ ಇಲ್ಲ|ಆಗುತ್ತಿಲ್ಲ|ಆಗಲ್ಲ|ಬರ್ತಾ ಇಲ್ಲ|ಬರ್ತಿಲ್ಲ)*
        (?:ಬಿದ್ದು|ಬಿದ್ದ|ಬಿದ್ದಿ)* …6 (?:ಏಳ|ಎದ್ದ|ರಕ್ತ|ತಲೆ|ಕದಲ|ಮೂಳೆ|ಪ್ರಜ್ಞೆ)*
        (?:ಮೆಟ್ಟಿಲ|ಬಾತ್ರೂಮ|ಬಾತ್‌ರೂಮ|ಬಚ್ಚಲ|ಟೆರೇಸ್)* …3 ಬಿದ್ದ*
        (?:ನಾನು|ಅಪ್ಪ|ಅಮ್ಮ|ಅಜ್ಜ|ಅಜ್ಜಿ|ಅವರು|ತಾತ) …1 (?:ಬಿದ್ದಿ|ಬಿದ್ದು|ಬಿದ್ದುಬಿಟ್ಟ|ಬಿದ್ಬಿಟ್ಟ)*
        ರಕ್ತ …3 (?:ಬರ್ತ|ಸುರಿ|ಹೋಗ್ತ|ನಿಲ್ತಿಲ್ಲ|ವಾಂತಿ|ಸೋರ|ಹರಿ|ನಿಲ್ಲ್ತಾ ಇಲ್ಲ)*
        (?:ತುಂಬಾ|ಜಾಸ್ತಿ|ಬಹಳ) ರಕ್ತ*
        ತಲೆ ಒಡೆದ*
        (?:ಬೆಂಕಿ|ಬೆಂಕಿಯ)* …2 (?:ಬಿದ್ದ|ಬಿದ್ದಿ|ಹೊತ್ತ|ಹತ್ತಿ|ಹಬ್ಬ|ಹೊತ್ತಿ|ಉರಿ)*
        (?:ಮನೆ|ಅಡುಗೆಮನೆ|ಅಡುಗೆ ಮನೆ|ಮನೇಲಿ)* …3 (?:ಉರೀತ|ಉರಿಯು|ಸುಟ್ಟು|ಹೊಗೆ)*
        ಹೊಗೆ* …3 (?:ತುಂಬ|ಬರ್ತ)*
        (?:ಗ್ಯಾಸ್|gas|ಸಿಲಿಂಡರ್)* …4 (?:ವಾಸನೆ|ಲೀಕ್|leak|smell|ಸೋರಿ)*
        (?:ಮನೇಲಿ|ಮನೆಗೆ|ಮನೆಯೊಳಗೆ|ಮನೆಯಲ್ಲಿ|ಯಾರೋ|ಕಳ್ಳ|ಒಳಗೆ)* …3 (?:ನುಗ್ಗ|ನುಗ್ಗಿ|ಒಳಗೆ ಬಂದ)*
        (?:ಕಳ್ಳ|ಕಳ್ಳರು|ದರೋಡೆಕೋರ)* …2 (?:ಬಂದ|ನುಗ್ಗ)*
        (?:ಬಾಗಿಲು|ಬಾಗಿಲ|ಕಿಟಕಿ|ಬೀಗ)* …2 (?:ಒಡೆ|ಒಡಿ|ಒಡೀ|ಮುರಿ|ಮುರೀ|ತಳ್ಳ)*
        (?:ಚಾಕು|ಚಾಕೂ|ಗನ್|ಬಂದೂಕು) …2 (?:ತೋರಿ|ಹಿಡಿ|ಚುಚ್ಚ)*
        (?:ನನ್ನ|ನನ್ನನ್ನು|ನಂಗೆ|ನನಗೆ|ನನ್ನನ್ನ) …2 (?:ಹೊಡಿತ|ಹೊಡೀತ|ಹೊಡೆಯು|ಕೊಲ್ಲ|ಸಾಯ್ಸ|ಸಾಯಿಸ|ಹೊಡ್ದ)*
        (?:ಕಾಪಾಡ|ರಕ್ಷಿಸ)*
        (?:ಸಹಾಯ|ಹೆಲ್ಪ್) (?:ಮಾಡಿ|ಮಾಡು|ಬೇಕು)
        (?:ಮುಖ|ಬಾಯಿ|ತುಟಿ) …2 (?:ವಕ್ರ|ಸೊಟ್ಟ|ತಿರುಚ|ಓರೆ|ಒಂದು ಕಡೆ)*
        (?:ಕೈ|ಕಾಲು|ಮುಖ|ದೇಹ|ಒಂದು ಕಡೆ|ಬಲಗೈ|ಎಡಗೈ|ಬಲಭಾಗ|ಎಡಭಾಗ)* …4 (?:ಮರಗಟ್ಟ|ಜುಮ್|ಜೋಮು|ಸ್ವಾಧೀನ|ಶಕ್ತಿ ಇಲ್ಲ|ಅಲುಗಾಡ್ತಿಲ್ಲ|ಪಾರ್ಶ್ವವಾಯು|ಎತ್ತೋಕೆ ಆಗ್ತಿಲ್ಲ|ಸ್ಪರ್ಶ ಇಲ್ಲ)*
        (?:ಪಾರ್ಶ್ವವಾಯು|ಲಕ್ವ|ಲಕ್ವಾ|ಪ್ಯಾರಾಲಿಸಿಸ್)*
        (?:ಮಾತು|ನಾಲಿಗೆ|ಮಾತಾಡೋಕೆ) …2 (?:ತೊದಲ|ಬರ್ತಿಲ್ಲ|ಬರ್ತಾ ಇಲ್ಲ|ಹೊರಳ್ತಿಲ್ಲ|ತಡವರಿಸ)*
        (?:ಬದುಕ|ಬದುಕೋಕೆ|ಬದುಕೋದು|ಬದುಕಲು|ಜೀವನ|ಬದುಕಿ|ಜೀವ)* …3 (?:ಇಷ್ಟ ಇಲ್ಲ|ಇಷ್ಟ ಆಗ್ತಿಲ್ಲ|ಇಷ್ಟವಿಲ್ಲ|ಬೇಡ|ಸಾಕಾಗಿದೆ|ಸಾಕು|ಮುಗಿಸ|ತೆಗೆದುಕೊ|ಕಳೆದುಕೊ|ಅರ್ಥ ಇಲ್ಲ|ಪ್ರಯೋಜನ ಇಲ್ಲ)*
        (?:ಸಾಯಬೇಕು|ಸಾಯ್ಬೇಕು|ಸತ್ತು|ಸತ್ತೋಗ|ಸಾಯ್ತೀನಿ|ಸಾಯೋಣ|ಸಾಯಲು)*
        (?:ಎಲ್ಲ|ಎಲ್ಲಾ|ಎಲ್ಲವನ್ನೂ|ನನ್ನನ್ನೇ) …1 (?:ಮುಗಿಸ|ಮುಗಿಸಿ|ಅಂತ್ಯ)*
        ಆತ್ಮಹತ್ಯೆ*
        ನೇಣು*
        (?:ಜಿಗಿದು|ಜಿಗಿತೀನಿ|ಹಾರಿಬಿಡ|ಹಾರ್ತೀನಿ|ಜಿಗೀತ|ಹಾರಿ ಬಿಡ|ಧುಮುಕ)*
        ನಾನು (?:ಇಲ್ಲದೇ|ಇಲ್ಲದೆ|ಇಲ್ದೇ|ಇಲ್ಲದಿದ್ರೆ|ಇಲ್ಲಾಂದ್ರೆ|ಇಲ್ಲದಿದ್ದರೆ)*
        (?:ತುಂಬಾ|ಎಲ್ಲಾ|ಎಲ್ಲ|ನಿದ್ದೆ|ನಿದ್ರೆ|ಜಾಸ್ತಿ|ಪೂರ್ತಿ|ಬಾಟಲಿ) …3 (?:ಮಾತ್ರೆ|ಔಷಧಿ|tablet|ಟ್ಯಾಬ್ಲೆಟ್)* …2 (?:ತಿಂದ|ನುಂಗಿ|ತಗೊಂಡ|ತೆಗೆದುಕೊಂಡ|ಕುಡಿದ)*
        (?:ಔಷಧಿ|ಮಾತ್ರೆ|ಔಷಧಿಗಳ)* …1 (?:ಕೈಲಿ|ಕೈಯಲ್ಲಿ)*
        (?:ವಿಷ|ಫಿನಾಯಿಲ್|ಆಸಿಡ್|ಸೀಮೆಎಣ್ಣೆ|ಪಾಯ್ಸನ್)* …2 (?:ಕುಡಿ|ತಿಂದ|ನುಂಗಿ|ಸೇವಿಸ)*
        (?:ಗಂಟಲ|ಗಂಟಲಲ್ಲಿ|ಗಂಟಲಿನಲ್ಲಿ)* …3 (?:ಸಿಕ್ಕ|ಸಿಕ್ಕಿ|ಅಂಟ|ಸಿಲುಕ)*
        ನೀಲಿ …1 (?:ಆಗ್ತ|ಆಗಿದೆ|ಬಣ್ಣ)*
        (?:ಹಾವು|ಚೇಳು) …1 (?:ಕಚ್ಚ|ಕಡಿ|ಕುಟುಕ)*
        (?:electric|ಎಲೆಕ್ಟ್ರಿಕ್|ಕರೆಂಟ್|ಶಾಕ್|shock|ವಿದ್ಯುತ್) …1 (?:shock|ಶಾಕ್|ಹೊಡೆ|ಹೊಡಿ|ತಗುಲ)*
        ತಲೆ …1 (?:ತಿರುಗ|ಸುತ್ತ|ಸುತ್ತು)* …5 (?:ಬೆವರು|ವಾಂತಿ|ಎದೆ|ಬಿದ್ದ|ಕತ್ತಲೆ|ವಾಸನೆ)*
        ಕಣ್ಣ* …2 (?:ಕತ್ತಲೆ|ಕತ್ತಲು|ಮಂಜು)*
        (?:heart|ಹಾರ್ಟ್|ಹೃದಯ)* …1 (?:attack|ಅಟ್ಯಾಕ್|ಆಘಾತ|ಅಟಾಕ್)*
        (?:stroke|ಸ್ಟ್ರೋಕ್|ಫಿಟ್ಸ್|ಮೂರ್ಛೆ) …1 (?:ಬಂದ|ಬರ್ತ|ಆಗಿ|ಆಯ್ತ)*
        (?:ambulance|ಆಂಬುಲೆನ್ಸ|ಆ್ಯಂಬುಲೆನ್ಸ|108)*
        (?:police|ಪೊಲೀಸ|ಪೋಲಿಸ)* …1 (?:ಕರಿ|ಕರೆ|ಕರೀ|ಫೋನ್)*
        ಯಾರನ್ನಾದರೂ …1 (?:ಕರೆ|ಕರಿ|ಕರೀ)*
        (?:ಮುಳುಗ್ತ|ಮುಳುಗು|ಸಿಕ್ಕಿಹಾಕಿಕೊಂಡ|ಸಿಕ್ಕಾಕೊಂಡ)*
        (?:accident|ಆಕ್ಸಿಡೆಂಟ್|ಅಪಘಾತ) …1 (?:ಆಗಿ|ಆಯ್ತ)*
        (?:ದೇಹ|ಆರೋಗ್ಯ|ಮೈ) …1 (?:ತುಂಬಾ|ಬಹಳ) (?:ಕೆಟ್ಟ|ಹದಗೆಟ್ಟ|ಸರಿ ಇಲ್ಲ)*
        ಏನೋ ಆಗಿದೆ
        ಸುಟ್ಟ (?:ಗಾಯ|ಹೋಗ)*
    """,
    over=r"""
        ಬೆಂಕಿ ಕಾಯಿಸ*
        (?:ಪೇಪರ್|ಪತ್ರಿಕೆ|ಪೇಪರಲ್ಲಿ)*
        (?:ಚಿಕ್ಕವನಿದ್ದಾಗ|ಚಿಕ್ಕವಳಿದ್ದಾಗ|ಚಿಕ್ಕವರಿದ್ದಾಗ|ಚಿಕ್ಕಂದಿ)*
        (?:ಚಳಿ|ಚಳೀ)* …4 (?:ಮರಗಟ್ಟ|ಜೋಮು|ಬೆರಳು)*
        (?:ಬೆಕ್ಕು|ಹಕ್ಕಿ)*
        ಕಳ್ಳ (?:ಪೊಲೀಸ್|ಪೋಲಿಸ್)*
        (?:ಬೆಲೆ|ರೇಟ್)* …3 (?:ಬೆಂಕಿ|ಉರಿ)*
        (?:ಬಡಗಿ|ಮೇಸ್ತ್ರಿ)*
        (?:ಬಾಗಿಲು|ಕಿಟಕಿ) (?:ಮುರಿದಿದೆ|ಮುರಿದೋ*)
        (?:ಹೋದ|ಕಳೆದ|ಹಿಂದಿನ) (?:ವರ್ಷ|ತಿಂಗಳ|ವಾರ|ಸಲ|ಬಾರಿ)*
        *(?:ವರ್ಷದ|ವರ್ಷಗಳ|ತಿಂಗಳ|ದಿನದ|ದಿನಗಳ|ವಾರದ|ವರ್ಷ) (?:ಹಿಂದೆ|ಕೆಳಗೆ|ಮುಂಚೆ|ಮೊದಲು)
        (?:ಮೊದಲು|ಮುಂಚೆ|ಹಿಂದೆ|ಚಿಕ್ಕವ)* …4 (?:ಇತ್ತು|ಬರ್ತಿತ್ತು|ಆಗ್ತಿತ್ತು|ಬರುತ್ತಿತ್ತು)
        (?:ಸಿನಿಮಾ|ಸಿನೆಮಾ|ಸೀರಿಯಲ್|ಧಾರಾವಾಹ|ನಾಟಕ|ಕಥೆ|ಸುದ್ದಿ|ಪುಸ್ತಕ|ಟಿವಿ|ಕನಸ|ಫಿಲ್ಮ|ಚಿತ್ರ)*
        (?:ನಿನ್ನೆ|ಮೊನ್ನೆ)
        ನಕ್ಕ* …2 (?:ಸತ್ತ|ಸಾಯ|ಹೊಟ್ಟೆ|ಸುಸ್ತ)*
        (?:ಬಿಸಿಲ|ಸೆಕೆ|ಬಿಸಿ)* …3 (?:ಸಾಯ|ಕೊಲ್ಲ|ಸತ್ತ)*
    """,
    fine=r"""
        (?:ಈಗ|ಇವಾಗ) …2 (?:ಚೆನ್ನಾಗಿ|ಆರಾಮ|ಪರವಾಗಿಲ್ಲ|ಸರಿ ಹೋ|ಸರಿಯಾ|ವಾಸಿ|ಹುಷಾರ)*
        (?:ವಾಸಿಯಾ|ಗುಣವಾ|ಹುಷಾರಾ)*
        (?:ಆಸ್ಪತ್ರೆಯಿಂದ|ಹಾಸ್ಪಿಟಲ್ ಇಂದ|ಆಸ್ಪತ್ರೆ ಇಂದ) …1 (?:ಮನೆ|ಬಂದ)*
    """,
    none=r"ಇಲ್ಲ|ಬರಲ್ಲ|ಆಗಲ್ಲ",
)

_MALAYALAM = Alarms(
    signs=signs_of.MALAYALAM,
    letters=r"[\u0d00-\u0d7f]",
    call=r"phone*|call*|ഫോണ*|കോള*|കോൾ*|വിളി|വിളിക*|വിളിക്കല*|വിളിയ*|റിങ്|ring",
    dont=(
        r"(?:ചെയ്യ|അയക്ക|അയയ്ക്ക|വിടര|തര|വര|വിളിക്ക|വിളിപ്പിക്ക|നോക്ക|അടിക്ക)(?:രുത്|രുതേ|രുതെന്ന്|ണ്ട|േണ്ട|ണ്ടാ|േണ്ടാ|ല്ലേ|രുത)*"
        r"|(?:ചെയ്യാൻ|വിളിക്കാൻ|വിളിക്കാനും) …1 (?:നിൽക്കണ്ട|നിൽക്കരുത്|പാടില്ല|നോക്കരുത്|വരണ്ട|വരരുത്)"
    ),
    again=r"ഇനി|ഇനിയും|ഇനിമുതൽ|ഇനിമേൽ|ഇനിയൊരിക്കലും|ഒരിക്കലും|വീണ്ടും|നാളെ മുതൽ|ഇന്ന് മുതൽ|രണ്ടാമത്*|മേലാൽ|മേലിൽ",
    machine=r"മെഷീ*|മെഷി*|machine*|റോബ*|robot*|ai|എഐ*|computer*|കമ്പ്യൂട്ടർ*",
    end=r"നിർത്ത*|നിറുത്ത*|(?:ഓഫ്|കട്ട്|cut|off|stop|സ്റ്റോപ്പ്) (?:ചെയ്യ|ചെയ്ത|ആക്ക)*",
    unwanted=(
        r"വേണ്ട*|ഇഷ്ടമല്ല*|ഇഷ്ടമില്ല*|ഇഷ്ടപ്പെട(?:ുന്നില്|ില്)*|ആവശ്യമില്ല*|ആവശ്യം ഇല്ല*|താല്പര്യമില്ല*|താൽപ്പര്യമില്ല*|താൽപര്യമില്ല*|(?:താല്പര്യം|താൽപ്പര്യം|ഇഷ്ടം) ഇല്ല*|മടുത്തു*|മടുപ്പ*|എടുക്കില്ല"
    ),
    number=r"നമ്പർ*|നമ്പറ*|നംബർ*|number*|ലിസ്റ്റ*|list*",
    remove=r"ഒഴിവാക്ക*|മായ്ക്ക*|മായ്ച്ച*|നീക്ക*|കളയ*|കളഞ്ഞ*|എടുത്തുകള*|എടുത്തു മാറ്റ*|മാറ്റ*|(?:delete|remove|cut|block|ഡിലീറ്റ്|റിമൂവ്|കട്ട്|ബ്ലോക്ക്) (?:ചെയ്യ|ചെയ്ത|ആക്ക)*",
    stops=r"""
        (?:എന്നെ|എനിക്ക്|എനിക്കി|ഞങ്ങളെ) …3 (?:വിളിക്കരുത്|വിളിക്കരുതേ|വിളിക്കരുതെന്ന്|വിളിക്കണ്ട|വിളിക്കേണ്ട|വിളിക്കല്ലേ)
        (?:ഇനി|ഒരിക്കലും|മേലിൽ|മേലാൽ) …4 (?:വിളിക്കരുത്|വിളിക്കരുതേ|വിളിക്കരുതെന്ന്|വിളിക്കണ്ട|വിളിക്കേണ്ട|വിളിക്കല്ലേ|വിളിക്കാൻ നോക്കരുത്|വിളിക്കാനും നിൽക്കണ്ട)
        (?:എന്നെ|ഞങ്ങളെ) …3 (?:ശല്യ|ബുദ്ധിമുട്ടിക്ക|ഡിസ്റ്റർബ്|disturb|ഉപദ്രവിക്ക)* …1 (?:ചെയ്യരുത്|ചെയ്യല്ലേ|രുത്|ചെയ്യണ്ട|പ്പെടുത്തരുത്)*
        (?:ശല്യപ്പെടുത്ത|ബുദ്ധിമുട്ടിക്ക|ഉപദ്രവിക്ക)(?:രുത്|ല്ലേ|ണ്ട)*
        ശല്യം …1 (?:ചെയ്യരുത്|ചെയ്യല്ലേ|സഹിക്ക)*
        എന്നെ …1 (?:വെറുതെ|ഒറ്റയ്ക്ക്) …1 വിട*
        (?:ബന്ധപ്പെട|contact|കോൺടാക്ട്)* …1 (?:രുത്|ചെയ്യരുത്|നിൽക്കണ്ട|ണ്ട)*
        ബന്ധപ്പെടരുത്*
        (?:വിളിക്കാതിരി|വിളിക്കാതെ ഇരി|വിളിക്കാതിരുന്ന)* …2 (?:നല്ല|മതി|സന്തോഷ|സമാധാന)*
        {call} (?:വരുന്നത്|ചെയ്യുന്നത്|വിളിക്കുന്നത്) …1 (?:നിർത്ത|നിറുത്ത)*
        വിളിക്കുന്നത് …1 (?:നിർത്ത|നിറുത്ത|ഇഷ്ടമല്ല|ഇഷ്ടമില്ല)*
        (?:വിളിക്കേണ്ട|വിളിക്കണ്ട) …1 (?:ആവശ്യ|കാര്യ)*
        ഇത് …2 അവസാനത്തെ {call}
    """,
    doubtful=r"""
        (?:വിളിക്കല്ലേ|വിളിക്കണ്ട|വിളിക്കേണ്ട|വിളിക്കാണ്ട|വിളിക്കല്ല|വിളിക്കാതെ കെട്ടോ|വിളിക്കരുത്)*
        {call} …1 (?:ചെയ്യല്ലേ|ചെയ്യണ്ട|ചെയ്യേണ്ട|ചെയ്യരുത്)*
    """,
    for_good=r"""
        ഒരിക്കലും
        ഇനിയൊരിക്കലും
        ഇനി
        (?:നാളെ|ഇന്ന്|ഇപ്പോൾ) മുതൽ
        മേലാൽ
        മേലിൽ
        എന്നെന്നേ*
    """,
    another_time=r"""
        (?:ഇപ്പോ|ഇപ്പോൾ|ഇപ്പൊ|ഇന്ന്|ഇന്നിനി|ഈ സമയ*|ഈ നേര*|രാത്രി*|ഉച്ച*|രാവിലെ|ഓഫീസ്*)(?! മുതൽ)
        (?:പിന്നെ|പിന്നീട്|വൈകുന്നേര*|വൈകിട്ട്|നാളെ|ഞായറാഴ്ച|ശനിയാഴ്ച|*മണിക്ക്|കഴിഞ്ഞ്) …2 (?:വിളിക്ക|വിളിച്ച|ചെയ്യ|സംസാരിക്ക|നോക്ക|മതി)*
    """,
    told=r"""
        (?:അവനോട്|അവളോട്|അവരോട്|മോളോട്|മോനോട്|(?!എന്ന|നിങ്ങ|നിന്ന|ഞങ്ങ)\S+ോട്) …1 (?:പറഞ്ഞു|പറഞ്ഞിട്ടുണ്ട്|പറഞ്ഞിരുന്നു|പറഞ്ഞതാ|പറഞ്ഞതാണ്|പറഞ്ഞിട്ടുള്ളതാ)
        (?!ഞാൻ )\S+ (?:പറഞ്ഞു|പറഞ്ഞിരുന്നു|പറയുന്നു|പറഞ്ഞത്)
    """,
    dangers=r"""
        (?:നെഞ്ച|നെഞ്ചി|നെഞ്ചു|ഹൃദയ|മാറി)* …5 (?:വേദന|ഭാരം|ഭാരമ|പ്രഷർ|സമ്മർദ്ദ|എരി|പിടിത്ത|മുറുക്ക|pain|കടച്ചി|ഇടിപ്പ്|അമർത്ത)*
        വേദന* …2 (?:നെഞ്ച)*
        (?:ശ്വാസ|ശ്വാസം|ശ്വസി|ശ്വാസോ)* …3 (?:പറ്റുന്നില്ല|പറ്റുന്നി|ബുദ്ധിമുട്ട|മുട്ട|മുട്ടു|കിട്ടുന്നില്ല|കഴിയുന്നില്ല|നിന്നു|തടസ്സ|തടസ|വിമ്മി|വലിക്കാൻ|നിലച്ചു)*
        (?:ശ്വാസതടസ്സ|ശ്വാസതടസ|ശ്വാസംമുട്ട|ശ്വാസമുട്ട|വീർപ്പുമുട്ട)*
        (?:ബോധം|ബോധമി|ബോധ|ബോധംകെട്ട)* …1 (?:പോയി|ഇല്ല|കെട്ട|ില്ല|നഷ്ട|വരുന്നില്ല|മറഞ്ഞു|പോയ)*
        (?:ബോധമില്ല|ബോധംകെട്ട|ബോധരഹിത|തലകറങ്ങി വീണ)*
        (?:മറുപടി|പ്രതികര|റെസ്പോൺസ്|response|അനക്ക) …1 (?:ഇല്ല|തരുന്നില്ല|ക്കുന്നില്ല)*
        (?:പ്രതികരിക്കുന്നില്ല|അനങ്ങുന്നില്ല|എഴുന്നേൽക്കുന്നില്ല|എണീക്കുന്നില്ല|ഉണരുന്നില്ല|മിണ്ടുന്നില്ല|അനക്കമില്ല|കണ്ണ് തുറക്കുന്നില്ല)*
        (?:എഴുന്നേൽക്കാൻ|എണീക്കാൻ|നിൽക്കാൻ|അനങ്ങാൻ|നടക്കാൻ|സംസാരിക്കാൻ|ഉയർത്താൻ|പൊക്കാൻ) …1 (?:പറ്റുന്നില്ല|കഴിയുന്നില്ല|വയ്യ|പറ്റണില്ല|ബുദ്ധിമുട്ട)*
        (?:വീണു|വീണ|വീണി)* …6 (?:എഴുന്നേൽ|എണീ|രക്ത|ചോര|തല|അനങ്ങ|എല്ല്|ബോധ|ഒടിഞ്ഞ)*
        (?:കോണിപ്പടി|പടി|ബാത്ത്റൂമ|ബാത്റൂമ|സ്റ്റെപ്പ|ടെറസ്|കട്ടിലി)* …4 വീണ*
        (?:ഞാൻ|അച്ഛൻ|അമ്മ|അപ്പൂപ്പൻ|അമ്മൂമ്മ|മുത്തശ്ശി) …1 വീണ(?:ു|ുപോയി|ു പോയി)*
        (?:രക്തം|ചോര|ബ്ലഡ്) …3 (?:വരുന്ന|ഒഴുക|പോകുന്ന|നിൽക്കുന്നില്ല|ഛർദ്ദി|വാർന്ന|പോവുന്ന|ഒലിക്ക)*
        (?:ഒരുപാട്|ഭയങ്കരമായി|കുറെ|നല്ല) (?:രക്ത|ചോര)*
        തല പൊട്ടി*
        (?:തീ|തീയ്) …2 (?:പിടിച്ച|പിടിക്ക|കത്ത|പടര|ആളി)*
        തീപിടിച്ച*
        (?:വീട്|അടുക്കള|വീടി)* …3 (?:കത്തുന്ന|കത്തി|പുക)*
        പുക* …3 (?:നിറഞ്ഞ|വരുന്ന|മൂടി)*
        (?:ഗ്യാസ്|ഗ്യാസി|gas|സിലിണ്ടർ)* …4 (?:മണം|മണക്ക|ലീക്ക്|leak|ചോർ|നാറ്റം)*
        (?:വീട്ടിൽ|വീട്ടിനുള്ളിൽ|ആരോ|കള്ളൻ|അകത്ത്) …3 (?:കയറി|കേറി|അതിക്രമിച്ച)*
        (?:കള്ളൻ|കള്ളന്മാർ|കൊള്ളക്കാ)* …2 (?:കയറി|കേറി|വന്ന)*
        (?:വാതിൽ|വാതിലി|ജനൽ|ജനല|പൂട്ട്)* …2 (?:പൊളിക്ക|തകർക്ക|ഇടിക്ക|പൊട്ടിക്ക|തള്ളി|ചവിട്ടി)*
        (?:കത്തി|തോക്ക്) …2 (?:കാണിച്ച|കാട്ടി|കൊണ്ട്|പിടിച്ച|കുത്ത)*
        എന്നെ …2 (?:അടിക്കുന്ന|തല്ലുന്ന|കൊല്ലും|കൊല്ലാൻ|ഉപദ്രവിക്കുന്ന|കൊല്ലുന്ന|ഇടിക്കുന്ന)*
        (?:രക്ഷിക്ക|രക്ഷിക്കണേ|രക്ഷിക്കൂ)*
        (?:സഹായിക്കൂ|സഹായിക്കണേ|സഹായം വേണം|സഹായിക്ക്|ഹെൽപ്പ് ചെയ്യ)*
        (?:മുഖം|വായ|ചുണ്ട്) …2 (?:കോടി|കോടു|വലിഞ്ഞ|ഒരു വശത്ത|തൂങ്ങ)*
        (?:കൈ|കൈകൾ|കൈയും|കാൽ|കാല|മുഖം|ശരീരം|ഒരു വശം|വലതു|ഇടതു) …4 (?:തളർന്ന|മരവിച്ച|മരവി|ഇക്കിളി|തരിപ്പ്|തരിക്ക|അനക്കാൻ|സ്വാധീനം)*
        (?:പക്ഷാഘാത|തളർവാത)*
        (?:സംസാരം|സംസാര|നാവ്|നാക്ക്|വാക്കുകൾ)* …2 (?:കുഴയ|കുഴഞ്ഞ|വ്യക്തമ|ഇടറ)*
        (?:ജീവിക്കണ്ട|ജീവിക്കേണ്ട|ജീവിക്കാൻ വയ്യ|ജീവിക്കണമെന്നില്ല)*
        (?:ജീവിക്ക|ജീവിക്കാൻ|ജീവിതം|ജീവിച്ച|ജീവൻ)* …3 (?:വയ്യ|വേണ്ട|ആഗ്രഹമില്ല|താല്പര്യമില്ല|അവസാനിപ്പി|മടുത്ത|തോന്നുന്നില്ല|ഒടുക്ക|ഇഷ്ടമില്ല|കാര്യമില്ല)*
        (?:മരിക്കണം|മരിക്കാൻ|ചാകണം|ചാവണം|ചത്താൽ|മരിച്ചാൽ മതി|ചാകാൻ)*
        എല്ലാം …1 (?:അവസാനിപ്പി|തീർക്ക|തീർത്ത)*
        ആത്മഹത്യ*
        തൂങ്ങി* …1 (?:മരിക്ക|ചാക|ചാവ)*
        (?:താഴേക്ക്|താഴെ|മുകളിൽ|റൂഫി|പാല|പുഴ|കിണറ്റി)* …6 (?:ചാടും|ചാടാൻ|ചാടി|ചാടു)*
        ഞാൻ (?:ഇല്ലാതിരി|ഇല്ലെങ്കിൽ|ഇല്ലാതായാൽ|ഇല്ലാണ്ടായാൽ)*
        ഉറക്കഗുളിക* …3 (?:കഴിച്ച|വിഴുങ്ങി)*
        (?:കുറെ|കുറേ|ഒരുപാട്|എല്ലാ|മുഴുവൻ|ഉറക്ക|കുറച്ചധികം) …3 (?:ഗുളിക|മരുന്ന|tablet)* …2 (?:കഴിച്ച|വിഴുങ്ങി|എടുത്ത് കഴിച്ച)*
        (?:മരുന്ന|ഗുളിക)* …2 കയ്യി*
        (?:വിഷം|ഫിനൈൽ|ആസിഡ്|മണ്ണെണ്ണ|കീടനാശിനി) …2 (?:കുടിച്ച|കഴിച്ച|വിഴുങ്ങി)*
        (?:തൊണ്ട|തൊണ്ടയിൽ)* …3 (?:കുടുങ്ങി|തടഞ്ഞ|കുടുങ്ങിയ|കുരുങ്ങി)*
        നീല* …2 (?:നിറ|ആകുന്ന|ആയി|മാറ)*
        (?:പാമ്പ്|പാമ്പു|തേൾ) …1 (?:കടിച്ച|കൊത്തി|കുത്തി)*
        (?:electric|ഇലക്ട്രിക്|കറന്റ്|ഷോക്ക്|shock|വൈദ്യുതി) …1 (?:shock|ഷോക്ക്|അടിച്ച|ഏറ്റ|ഏറ്റു)*
        തല …1 (?:കറങ്ങ|ചുറ്റ)* …5 (?:വിയർ|ഛർദ്ദി|നെഞ്ച|വീണ|ഇരുട്ട|മണം)*
        കണ്ണ* …2 (?:ഇരുട്ട|ഇരുണ്ട|മങ്ങു)*
        (?:heart|ഹാർട്ട്|ഹൃദയ)* …1 (?:attack|അറ്റാക്ക്|ആഘാത|അറ്റാക്)*
        ഹൃദയാഘാത*
        (?:stroke|സ്ട്രോക്ക്|ഫിറ്റ്സ്|അപസ്മാര)* …1 (?:വന്ന|വരുന്ന|ഇളകി)*
        (?:ambulance|ആംബുലൻസ|108)*
        (?:police|പോലീസ|പൊലീസ)* …1 (?:വിളിക്ക|വിളിക്കൂ|വിളി)*
        ആരെയെങ്കിലും …1 (?:ഒന്ന് )?വിളിക്ക*
        (?:മുങ്ങി|മുങ്ങുന്ന|കുടുങ്ങിക്കിടക്ക)*
        (?:accident|ആക്സിഡന്റ്|അപകടം) …1 (?:പറ്റി|ആയി|ഉണ്ടായി)*
        (?:ശരീരം|ആരോഗ്യം) …1 (?:വല്ലാതെ|തീരെ|ഭയങ്കര) (?:വഷള|വയ്യ|മോശ)*
        തീരെ വയ്യ
        പൊള്ള(?:ലേ|ി)*
    """,
    over=r"""
        (?:പത്രത്തിൽ|പേപ്പറിൽ)*
        (?:തണുപ്പ|മഞ്ഞ)* …4 (?:മരവി|തരി|വിരല)*
        (?:പൂച്ച|പക്ഷി)*
        കള്ളനും പോലീസ*
        തീ വില*
        (?:ആശാരി|മേസ്തിരി)*
        (?:കഴിഞ്ഞ|പോയ) (?:വർഷ|കൊല്ല|മാസ|ആഴ്ച|തവണ|ദിവസ)*
        *(?:വർഷം|കൊല്ലം|മാസം|ദിവസം|ആഴ്ച) (?:മുമ്പ്|മുൻപ്|മുന്നേ|മുമ്പേ)
        (?:പണ്ട്|മുമ്പ്|മുൻപ്|ചെറുപ്പത്തിൽ|കുട്ടിക്കാല)*
        (?:സിനിമ|സീരിയല|നാടക|കഥ|വാർത്ത|പുസ്തക|ടിവി|സ്വപ്ന|പട)*(?:യിൽ|യിലെ|ത്തിൽ|ത്തിലെ|യുടെ|ത്തിന്റെ|ിൽ)
        (?:ഇന്നലെ|ഇന്നലെ രാത്രി)
        ചിരിച്ച* …2 (?:ചത്ത|മരിച്ച|മരിക്ക|വയറ്)*
        (?:ചൂട്|വെയില)* …3 (?:കൊല്ല|ചാക|ചത്ത)*
    """,
    fine=r"""
        (?:ഇപ്പോ|ഇപ്പോൾ|ഇപ്പൊ) …2 (?:കുഴപ്പമില്ല|സുഖ|ഭേദ|നന്നാ|ഓക്കെ|മാറി|ശരി)*
        (?:മാറിയിട്ടുണ്ട്|സുഖമായി|ഭേദമായി)
        ആശുപത്രി(?:യിൽ നിന്ന്|യിൽനിന്ന്|ന്ന്)* …1 (?:വീട്ട|വന്ന|തിരി)*
    """,
    none=r"ഇല്ല|വരില്ല|വരാറില്ല",
)

ALARMS = [
    _HINDI,
    _ENGLISH,
    _BENGALI,
    _MARATHI,
    _GUJARATI,
    _PUNJABI,
    _ODIA,
    _TAMIL,
    _TELUGU,
    _KANNADA,
    _MALAYALAM,
]
