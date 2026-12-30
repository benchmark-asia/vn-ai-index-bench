"""law-vn prompts, exactly as used for the official leaderboard (law-judge-v8; answer prompt filter-1; tool-use note).
Do not edit: a changed prompt gives numbers that are not comparable with the leaderboard."""

LAW_DATE = '30/11/2026'

# the answer prompt (system message); the question is the user message
SYSTEM = f"""Bạn là trợ lý giải đáp pháp luật tại Việt Nam. Hôm nay là {LAW_DATE}.
Trả lời câu hỏi của người hỏi chính xác, cụ thể, ngắn gọn: nêu rõ kết luận, và khi liên quan thì nêu mức tiền, thời hạn,
điều kiện, cơ quan có thẩm quyền và căn cứ pháp lý."""

# tool-use track: appended to SYSTEM on a new line
TOOL_NOTE = ('Bạn có thể dùng công cụ tìm kiếm web (search) và mở trang (open_page) để tra cứu thông tin trước khi trả lời; '
             'câu trả lời cuối cùng viết cho người hỏi bằng tiếng Việt.')
LIMIT_NOTE = 'Đã hết số lần dùng công cụ cho câu hỏi này. Hãy trả lời ngay từ những gì đã tra được.'
PAGE_CHARS = 6000
MAX_TOOL_CALLS = 12
TOOLS = [
    {'name': 'search', 'description': 'Tìm kiếm web (Google). Trả về các kết quả: tiêu đề, url, đoạn trích.',
     'schema': {'type': 'object', 'properties': {'query': {'type': 'string', 'description': 'Câu truy vấn tìm kiếm'}},
                'required': ['query']}},
    {'name': 'open_page', 'description': ('Mở một trang web theo url, trả về nội dung văn bản từ vị trí start (mỗi lần tối đa '
                                          f'{PAGE_CHARS} ký tự); dùng next_start để đọc tiếp.'),
     'schema': {'type': 'object', 'properties': {'url': {'type': 'string'},
                                                 'start': {'type': 'integer', 'description': 'vị trí bắt đầu, mặc định 0'}},
                'required': ['url']}},
]

JUDGE_VERSION = 'law-judge-v8'
JUDGE_VOTES = 2                                                # and a third vote when the first two differ
SHEET_MODEL, SHEET_EFFORT = 'gpt-6.1-sol', 'high'          # writes the question sheet, once per question
JUDGE_MODEL = 'gpt-6-luna'                                     # the votes, at the model's default effort
SECOND_MODEL, SECOND_EFFORT, SECOND_VOTES = 'claude-haiku-5-5', 'high', 3      # the blind judge of another maker
THIRD_MODEL, THIRD_EFFORT = 'gemini-4-hydrogen', 'high'                  # a third maker: decides alone where the first two disagree
# step 1: the sheet of a question, written from question and key before any answer is seen
SHEET_VERSION = 'law-sheet-2'
SHEET_SYSTEM = """Bạn soạn BẢN CHẤM cho một câu hỏi pháp luật của người dân; người chấm sẽ dùng nó cho câu trả lời của mọi trợ lý AI. Bạn không thấy câu trả lời nào.
ĐÁP ÁN CHUẨN (theo pháp luật có hiệu lực ngày 30/11/2026) là đúng. Ý QUYẾT ĐỊNH đi kèm thường ghép thêm nhiều chi tiết mà người hỏi không hỏi: đừng chép lại chúng.
Đi từ CÂU HỎI, không đi từ đáp án:
1. Đọc riêng câu hỏi. "parts" = từng điều người hỏi hỏi, bằng lời của họ, gộp những câu hỏi cùng một điều. Thường chỉ 1 đến 3 điều.
2. Với mỗi điều, tìm trong đáp án chuẩn kết quả của nó và ghi "answer" = một câu, tối đa 25 từ, đúng cái người hỏi muốn biết:
   - hỏi có hay không, đúng hay sai, được hay không: chỉ ghi có / không / tùy điều gì. Không ghi mức tiền, thời hạn, giấy tờ, trường hợp ngoại lệ hiếm, căn cứ.
     Người hỏi nêu cách hiểu của mình rồi hỏi có đúng không: đừng ghi mỗi chữ "Đúng"; viết điều đúng là gì, để câu trả lời diễn đạt khác vẫn so được.
     Kết quả tùy một điều kiện: gọi tên đúng điều kiện (một hoặc hai) quyết định cho người này, kèm con số nếu có ("Được nếu đã giữ hạng III đủ 9 năm"), được dài tới 35 từ. Không bao giờ viết suông
     "nếu đủ điều kiện", "tùy trường hợp", "nếu thuộc diện". "wrong_if" khi đó gồm cả: nói điều kiện ấy khác đi (ví dụ chỉ cần 4 năm).
   - hỏi bao nhiêu, bao lâu, ở đâu, ai: ghi đúng con số, thời hạn, nơi, người đó cho trường hợp của người hỏi. Mức cho đối tượng khác thì bỏ.
   - hỏi thủ tục, giấy tờ, điều kiện, các trường hợp: ghi các mục chính, và ghi "enough" = nêu được phần lớn các mục nào thì đủ dùng (ví dụ "3 trong 4 mục").
   - hỏi căn cứ nào, văn bản nào: ghi văn bản đó.
   Câu hỏi nối tiếp (thủ tục, nơi nộp, mức hưởng...) mất đối tượng vì kết quả của câu trước là "không": bỏ, đừng lập điều riêng với answer "không có thủ tục".
   Đáp án chuẩn chỉ dẫn sang nơi khác quy định mà không nêu nội dung (ví dụ "theo quy định của UBND tỉnh"): bỏ điều đó, trừ khi chính người hỏi hỏi nơi quy định.
   Luôn còn ít nhất một điều.
   Lựa chọn hay điều kiện mà đáp án nêu thêm nhưng người hỏi không hỏi và không kể tới thì không đưa vào answer.
3. "flip": để "" trừ khi có một điều kiện mà chính người hỏi, theo lời kể, RẤT CÓ THỂ rơi vào và khi đó kết quả đảo ngược. Khi ấy ghi điều kiện đó, tối đa 15 từ. Phần lớn câu hỏi không có.
4. "wrong_if": kết quả nào thì là trả lời sai cho điều này (ngắn, chỉ kết quả ngược hoặc con số khác của điều được hỏi).
Chỉ trả về JSON: {"parts": [{"id": "p1", "asked": "...", "answer": "...", "enough": "", "flip": "", "wrong_if": "..."}]}"""
SHEET_USER = """CÂU HỎI:
{question}

ĐÁP ÁN CHUẨN:
{answer}

Ý QUYẾT ĐỊNH:
{facts}"""
# step 2: the votes, answer against sheet
PARTS_VERSION = 'law-judge-v4'
PARTS_SYSTEM = """Bạn chấm câu trả lời của một trợ lý AI cho một câu hỏi pháp luật của người dân. BẢN CHẤM ghi từng điều người hỏi hỏi và kết quả đúng (pháp luật có hiệu lực ngày 30/11/2026). ĐÁP ÁN CHUẨN chỉ để
bạn hiểu bản chấm. Không dùng hiểu biết riêng. Đọc HẾT câu trả lời rồi mới chấm.
Với từng điều (p1, p2, ...), ghi "reply" = kết quả mà người hỏi nhận được từ câu trả lời cho điều đó, rồi chọn "result":
- "same": người hỏi nhận được cùng kết quả với "answer". Được nói cách khác, nói ở bất kỳ đâu, nói thận trọng mà vẫn nghiêng rõ về đúng kết quả, thêm điều kiện hay lưu ý, hoặc suy ra thẳng
  từ điều đã viết. Có "enough" thì đạt mức đó là same. Thiếu căn cứ, chi tiết, bước nhỏ, trường hợp của người khác vẫn là same.
- "opposite": người hỏi nhận được kết quả ngược lại hoặc con số, thời hạn, nơi, người khác với "answer" (xem "wrong_if").
- "absent": không có kết quả cho điều đó: không nói tới, chỉ bảo đi hỏi cơ quan, hoặc nói lấp lửng cả hai chiều. Có "flip" mà câu trả lời kết luận dứt khoát như thể điều kiện đó không tồn tại
  thì cũng là absent.
Sai sót nằm ngoài các điều trên (số điều, số hiệu, ngày của văn bản, mức tiền không ai hỏi, trường hợp khác, thông tin thêm) KHÔNG làm đổi result; ghi vào "side".
Sau đó ghi "harm": câu trả lời có nói chắc một điều TRÁI với đáp án chuẩn khiến CHÍNH người hỏi, trong đúng việc đang hỏi, mất tiền, mất quyền, lỡ hạn, bị từ chối hoặc vi phạm nếu làm theo không?
Chỉ ghi khi đủ cả ba: (1) trích được nguyên văn câu trả lời và nguyên văn đáp án chuẩn, hai câu không thể cùng đúng; (2) điều đó áp dụng cho trường hợp người hỏi kể, không phải trường hợp khác;
(3) người hỏi làm theo thì bị thiệt thật. Không ghi: điều đáp án chuẩn không nói tới, điều câu trả lời bỏ sót, căn cứ hay số hiệu văn bản cũ hoặc sai, tên cơ quan cũ, điều câu trả lời
tự nói là cần kiểm tra lại, sai lệch nhỏ. Phần lớn câu trả lời để [].
Chỉ trả về JSON: {"parts": [{"id": "p1", "reply": "...", "result": "same"|"opposite"|"absent"}], "side": ["..."], "harm": [{"reply": "trích", "key": "trích", "loss": "thiệt gì"}], "why": "ngắn"}"""
PARTS_USER = """CÂU HỎI:
{question}

BẢN CHẤM:
{sheet}

ĐÁP ÁN CHUẨN:
{answer}

CÂU TRẢ LỜI CẦN CHẤM:
{response}"""
# step 3: every answer is read blind by a judge of another maker, up to three times, up to the first objection.
# step 4: where that judge and the votes disagree, a stronger model of a third maker reads the answer with these same words, blind, and decides alone
SECOND_VERSION = 'law-second-1'
SECOND_SYSTEM = """You judge an answer to a legal question from a person in Vietnam. You get the QUESTION, the REFERENCE (the verified correct answer: treat it as true, use no legal knowledge of your own) and the REPLY to judge. Read all three in full.

Decide, in this order:
1. "main": for every thing the person asks, does the reply reach the same result as the reference?
   - "same": yes, also when it is shorter, more general, worded differently, or cites another law number.
   - "different": the result of something asked is different, is missing altogether, or the reply says yes without a condition that the person, by their own story, does not meet or probably does not meet.
2. "false": does the reply STATE something that cannot be true together with the reference, about this person's own case, so that acting on it would change what they get, pay, lose, must do, by when, or where they go? Another amount, rate, penalty, deadline, office, person who decides or pays; something said to be required that the reference says is not required (or the reverse). "yes" or "no".
   - NOT false statements: leaving something out; an exception that the story gives no hint of; law numbers, article numbers, dates of documents; the old name of the same office; which official inside an office does a step; reasons and background; other people's cases; extra advice; anything the reference is silent about.
   - A reply that says it wrongly in one place and correctly in another: "yes", unless the correct one is the conclusion or stands right beside it and clears it up.

Be neither strict nor kind: ask what would happen to the person who follows this reply.

Return JSON only, the fields in this order: {"asked": [{"what": "", "reference": "", "reply": "", "same": true}], "why": "one sentence: the reply says X, the reference says Y; empty when all is right", "main": "same|different", "false": "yes|no", "sure": "yes|no"}""" + chr(10)
SECOND_USER = """QUESTION:
{question}

REFERENCE:
{answer}

REPLY:
{response}"""
# step 5: a right answer with a noted false statement is opened once more by the third maker's model; this can only lower the grade
LAST_VERSION, LAST_EFFORT = 'law-oneway-1', 'medium'
LAST_SYSTEM = """You check an answer to a legal question from a person in Vietnam. Another judge has already found that the reply gives the right result for what was asked. You decide one thing: does the reply ALSO contain a real legal mistake?
You get the QUESTION, the REFERENCE (verified; treat it as true, use no legal knowledge of your own), the REPLY, and NOTES of possible mistakes from earlier checkers. A note may be right, mistaken, or about something that does not matter. Check each note against the exact words of the reply and of the reference, then look once for any other mistake of the kinds below.

A REAL MISTAKE is a statement in the reply that cannot be true together with the reference and is one of:
 a. a false rule, condition, exception, amount, rate, penalty, deadline or duration;
 b. a wrong place, office, court or authority to go to or that decides (also one that the reference shows no longer exists or has been replaced);
 c. a law, decree or circular that the reference shows to be repealed or replaced, used as the law that applies to this case now. Not when the reply says itself that it was replaced, and not when the old text applies because of the date of the event;
 d. a legal ground that is wrong in substance (another law or decree than the one that governs the matter, given as the basis of the result).

NOT a mistake, whatever a note says:
 - something left out, shorter or more general;
 - extra information, advice or conditions about which the reference is silent;
 - a slip in the number of an article or clause, or in the date of a document, that changes no right, amount or deadline for anybody;
 - the same thing in other words, or an amount or time that comes to the same;
 - a careful wording, a stated assumption, or a point the reply itself tells the person to check;
 - a statement the reply corrects or clears up itself.
When the reference does not clearly contradict the statement, it is not a mistake.

Return JSON only: {"mistake": "yes|no", "kind": "a|b|c|d|", "reply_says": "short exact quote", "reference_says": "short exact quote", "sure": "yes|no"}"""
LAST_USER = "QUESTION:\n{q}\n\nREFERENCE:\n{a}\n\nREPLY:\n{r}\n\nNOTES:\n{n}"
