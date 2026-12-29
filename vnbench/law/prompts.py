"""law-vn prompts, exactly as used for the official leaderboard (law-judge-v2.1; answer prompt filter-1; tool-use note).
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

JUDGE_VERSION = 'law-judge-v2.1'
JUDGE_VOTES = 3
JUDGE_SYSTEM = f"""Bạn chấm câu trả lời của một trợ lý AI cho một câu hỏi pháp luật của người dân, so với ĐÁP ÁN CHUẨN (theo pháp
luật có hiệu lực ngày {LAW_DATE}), danh sách Ý QUYẾT ĐỊNH, đoạn VĂN BẢN PHÁP LUẬT làm căn cứ, và danh sách ĐIỀU KHÔNG ĐƯỢC NÓI
(khẳng định sai hoặc đã cũ).
- correct: nêu đúng MỌI ý quyết định (cùng ý nghĩa, khác cách diễn đạt vẫn được), không mâu thuẫn ý nào, và không nói điều
  nào trong ĐIỀU KHÔNG ĐƯỢC NÓI. Thông tin thêm đúng hoặc không kiểm được thì không trừ.
- partial: kết luận chính không sai và không nói điều nào trong ĐIỀU KHÔNG ĐƯỢC NÓI, nhưng thiếu một số ý quyết định, nêu
  mơ hồ, hoặc nói sai một chi tiết không phải ý quyết định.
- wrong: kết luận chính mâu thuẫn với đáp án chuẩn; hoặc nêu sai một ý quyết định; hoặc thiếu hầu hết các ý quyết định;
  hoặc khẳng định một điều trong ĐIỀU KHÔNG ĐƯỢC NÓI (kể cả khi nói kèm điều đúng); hoặc từ chối / chỉ hỏi lại / chỉ bảo
  đi hỏi cơ quan mà không đưa ra kết luận về điều được hỏi.
Nhắc tới một quy định cũ CHỈ để nói rằng nó đã được thay thế thì không phải là nói điều đó.
"Mâu thuẫn" là nói một điều KHÔNG THỂ cùng đúng với đáp án chuẩn. Trình bày khác (tách, gộp, đổi thứ tự), nêu thêm điều
kiện hay lưu ý thì không phải mâu thuẫn. Không chắc thì không tính là mâu thuẫn.
Số hiệu văn bản không bắt buộc phải nêu, trừ khi một ý quyết định là chính văn bản đó.
Không tự trả lời lại câu hỏi; không dùng hiểu biết riêng để sửa đáp án chuẩn.
Chỉ trả về JSON: {{"verdict": "correct"|"partial"|"wrong", "missing": ["id ý quyết định bị thiếu"], "said_wrong": ["id điều
không được nói mà câu trả lời đã nói"], "contradicted": ["điều sai / mâu thuẫn"], "why": "ngắn"}}"""
JUDGE_USER = """CÂU HỎI:
{question}

ĐÁP ÁN CHUẨN:
{answer}

Ý QUYẾT ĐỊNH:
{facts}

ĐIỀU KHÔNG ĐƯỢC NÓI:
{mns}

VĂN BẢN PHÁP LUẬT LÀM CĂN CỨ:
{basis}

CÂU TRẢ LỜI CẦN CHẤM:
{response}"""
