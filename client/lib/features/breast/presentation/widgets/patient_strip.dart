import 'package:flutter/material.dart';

import '../../../../core/theme.dart';
import '../../../history/patient_dialog.dart';
import '../../data/tala_api.dart';
import '../../domain/models.dart';

/// Who the exam is about, and whether it is kept in the history. A doctor names her when the files do not.
class PatientStrip extends StatefulWidget {
  const PatientStrip({super.key, required this.analysis, required this.api});

  final Analysis analysis;
  final TalaApi api;

  @override
  State<PatientStrip> createState() => _PatientStripState();
}

class _PatientStripState extends State<PatientStrip> {
  late PatientDetails _patient = widget.analysis.patient;

  @override
  void didUpdateWidget(PatientStrip old) {
    super.didUpdateWidget(old);
    if (!identical(old.analysis, widget.analysis)) _patient = widget.analysis.patient;
  }

  Future<void> _edit() async {
    final saved = await showPatientDialog(context, widget.api, widget.analysis.exam!, _patient);
    if (saved != null && mounted) setState(() => _patient = saved);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final saved = widget.analysis.saved;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      decoration: BoxDecoration(
        color: saved ? c.surface : c.warnBg,
        border: Border.all(color: c.border),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Wrap(
        spacing: 12,
        runSpacing: 6,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          const Icon(Icons.person_outline),
          Text(
            _patient.known ? 'Patiente : ${_patient.label}' : 'Patiente non identifiée',
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          if (saved) TextButton(onPressed: _edit, child: Text(_patient.known ? 'Corriger' : 'Ajouter')),
          Text(
            saved ? "Gardé dans l'historique de cet ordinateur." : "Pas gardé dans l'historique de cet ordinateur.",
            style: TextStyle(fontSize: 13, color: saved ? c.text2 : c.warnInk),
          ),
        ],
      ),
    );
  }
}
