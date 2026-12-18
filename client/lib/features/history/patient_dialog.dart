import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../breast/data/tala_api.dart';
import '../breast/domain/models.dart';

/// Names the patient of an exam, or corrects it. Returns what was saved, or null.
Future<PatientDetails?> showPatientDialog(BuildContext context, TalaApi api, String exam, PatientDetails current) =>
    showDialog<PatientDetails>(context: context, builder: (_) => _PatientDialog(api, exam, current));

class _PatientDialog extends StatefulWidget {
  const _PatientDialog(this.api, this.exam, this.current);

  final TalaApi api;
  final String exam;
  final PatientDetails current;

  @override
  State<_PatientDialog> createState() => _PatientDialogState();
}

class _PatientDialogState extends State<_PatientDialog> {
  late final _name = TextEditingController(text: widget.current.name);
  late final _number = TextEditingController(text: widget.current.number);
  late final _birth = TextEditingController(text: _french(widget.current.birthDate));
  String? _message;
  bool _busy = false;

  static String _french(String iso) => iso.length == 10 ? '${iso.substring(8)}/${iso.substring(5, 7)}/${iso.substring(0, 4)}' : '';

  /// "02/03/1971" -> "1971-03-02"; null when it is not a date.
  static String? _iso(String french) {
    final parts = RegExp(r'^(\d{1,2})/(\d{1,2})/(\d{4})$').firstMatch(french.trim());
    if (parts == null) return null;
    final (day, month, year) = (int.parse(parts[1]!), int.parse(parts[2]!), int.parse(parts[3]!));
    final date = DateTime(year, month, day);
    // DateTime would turn 31/02 into 3 March: such a date is a mistake.
    if (date.day != day || date.month != month || date.isAfter(DateTime.now()) || year < 1900) return null;
    return date.toIso8601String().substring(0, 10);
  }

  @override
  void dispose() {
    for (final c in [_name, _number, _birth]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final birth = _birth.text.trim().isEmpty ? '' : _iso(_birth.text);
    final problem = _name.text.trim().isEmpty && _number.text.trim().isEmpty
        ? 'Indiquez au moins le nom ou le numéro de la patiente.'
        : birth == null
        ? 'Écrivez la date de naissance comme 02/03/1971.'
        : null;
    setState(() {
      _message = problem;
      _busy = problem == null;
    });
    if (problem != null) return;
    try {
      final saved = await widget.api.setPatient(
        widget.exam,
        PatientDetails(name: _name.text.trim(), number: _number.text.trim(), birthDate: birth!),
      );
      if (mounted) Navigator.pop(context, saved);
    } on TalaApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _message = e.message;
        _busy = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Patiente'),
    content: SizedBox(
      width: 400,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TextField(
            controller: _name,
            autofocus: true,
            decoration: const InputDecoration(labelText: 'Nom'),
          ),
          TextField(
            controller: _number,
            decoration: const InputDecoration(labelText: "Numéro de la patiente à l'hôpital"),
          ),
          TextField(
            controller: _birth,
            decoration: const InputDecoration(labelText: 'Date de naissance', hintText: '02/03/1971'),
            onSubmitted: (_) => _save(),
          ),
          const SizedBox(height: 10),
          Text("Le résultat de l'examen ne change pas.", style: TextStyle(fontSize: 13, color: context.tala.text2)),
          if (_message != null) ...[const SizedBox(height: 8), Text(_message!, style: TextStyle(color: context.tala.errInk))],
        ],
      ),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Annuler')),
      FilledButton(onPressed: _busy ? null : _save, child: const Text('Enregistrer')),
    ],
  );
}
