/// A request for help to the TALA team, and its answer (backend: GET, POST /api/help).
class HelpRequest {
  HelpRequest({
    required this.id,
    required this.at,
    required this.author,
    required this.message,
    this.logs = false,
    this.sent = false,
    this.answer = '',
    this.answeredAt,
  });

  factory HelpRequest.fromJson(Map<String, dynamic> j) => HelpRequest(
        id: j['id'] as String,
        at: DateTime.parse(j['at'] as String).toLocal(),
        author: j['author'] as String? ?? '',
        message: j['message'] as String? ?? '',
        logs: j['logs'] as bool? ?? false,
        sent: j['sent'] as bool? ?? false,
        answer: j['answer'] as String? ?? '',
        answeredAt: j['answered_at'] == null ? null : DateTime.parse(j['answered_at'] as String).toLocal(),
      );

  final String id, author, message, answer;
  final DateTime at;
  final DateTime? answeredAt;

  /// Whether the technical log went with it.
  final bool logs;

  /// False while it waits for internet.
  final bool sent;
}
