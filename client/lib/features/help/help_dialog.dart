import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/wording.dart';
import '../breast/data/tala_api.dart';
import 'help.dart';

/// For administrators: ask the TALA team for help, and read its answers. A request waits while there is no internet.
Future<void> showHelpRequestDialog(BuildContext context, TalaApi api) =>
    showDialog(context: context, builder: (_) => _HelpDialog(api));

class _HelpDialog extends StatefulWidget {
  const _HelpDialog(this.api);

  final TalaApi api;

  @override
  State<_HelpDialog> createState() => _HelpDialogState();
}

class _HelpDialogState extends State<_HelpDialog> {
  final _message = TextEditingController();
  List<HelpRequest>? _requests;
  bool _withLogs = false; // only if the administrator chooses it
  bool _busy = false;
  String? _problem, _done;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _message.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final requests = await widget.api.helpRequests();
      if (mounted) setState(() => _requests = requests);
    } on TalaApiException catch (e) {
      if (mounted) setState(() => _problem = e.message);
    }
  }

  Future<void> _send() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _problem = _done = null;
    });
    try {
      final sent = await widget.api.askForHelp(_message.text, withLogs: _withLogs);
      _message.clear();
      _done = "Enregistrée. Elle part vers l'équipe TALA dès qu'internet est disponible ; sa réponse s'affichera ici.";
      _requests = [sent, ...?_requests];
    } on TalaApiException catch (e) {
      _problem = e.message;
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final requests = _requests;
    return AlertDialog(
      title: const Text("Demander de l'aide à l'équipe TALA"),
      content: SizedBox(
        width: 560,
        child: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text("Décrivez le problème : ce que vous faisiez, ce qui s'est passé, le message affiché.",
                style: TextStyle(color: c.text2)),
            const SizedBox(height: 10),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: c.warnBg, borderRadius: BorderRadius.circular(10)),
              child: Text(
                "N'écrivez pas le nom d'une patiente, ni rien qui permette de la reconnaître.",
                style: TextStyle(color: c.warnInk, fontWeight: FontWeight.w600),
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _message,
              enabled: !_busy,
              minLines: 4,
              maxLines: 8,
              maxLength: 4000,
              decoration: const InputDecoration(labelText: 'Votre message', border: OutlineInputBorder()),
            ),
            CheckboxListTile(
              value: _withLogs,
              onChanged: _busy ? null : (v) => setState(() => _withLogs = v ?? false),
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              title: const Text('Joindre le journal technique de cet ordinateur'),
              subtitle: const Text("Les messages techniques de TALA Health, sans les images. Il aide l'équipe à "
                  'comprendre le problème.'),
            ),
            if (_problem case final problem?) Text(problem, style: TextStyle(color: c.errInk)),
            if (_done case final done?) Text(done, style: TextStyle(color: c.okInk)),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerRight,
              child: FilledButton(onPressed: _busy ? null : _send, child: Text(_busy ? 'Envoi…' : 'Envoyer')),
            ),
            const SizedBox(height: 16),
            Text('Vos demandes', style: heading(17)),
            const SizedBox(height: 6),
            if (requests == null && _problem == null)
              const Padding(padding: EdgeInsets.all(12), child: Center(child: CircularProgressIndicator()))
            else if (requests == null || requests.isEmpty)
              Text('Aucune pour le moment.', style: TextStyle(color: c.text2))
            else
              for (final r in requests) _Request(r),
          ]),
        ),
      ),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fermer'))],
    );
  }
}

class _Request extends StatelessWidget {
  const _Request(this.request);

  final HelpRequest request;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final r = request;
    final answeredAt = r.answeredAt;
    final state = answeredAt != null
        ? ''
        : r.sent
            ? " · Envoyée, en attente d'une réponse"
            : " · En attente d'internet pour partir";
    return Container(
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(border: Border.all(color: c.border), borderRadius: BorderRadius.circular(10)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('${frenchDate(r.at.toIso8601String())} · ${r.author}$state',
            style: TextStyle(fontSize: 13, color: c.text2)),
        const SizedBox(height: 4),
        Text(r.message),
        if (answeredAt != null) ...[
          const SizedBox(height: 10),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: c.accentSoft, borderRadius: BorderRadius.circular(8)),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text("Réponse de l'équipe TALA, le ${frenchDate(answeredAt.toIso8601String())}",
                  style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: c.accent)),
              const SizedBox(height: 4),
              Text(r.answer),
            ]),
          ),
        ],
      ]),
    );
  }
}
