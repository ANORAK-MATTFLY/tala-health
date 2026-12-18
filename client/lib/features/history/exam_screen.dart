import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/wording.dart';
import '../account/session.dart';
import '../breast/data/tala_api.dart';
import '../breast/domain/models.dart';
import '../breast/presentation/widgets/notices.dart';
import '../breast/presentation/widgets/results.dart';
import 'history.dart';
import 'outcome_card.dart';
import 'patient_dialog.dart';

/// A past exam, as it was given. Pops true when something changed (patient, or deleted).
class ExamScreen extends StatefulWidget {
  const ExamScreen({super.key, required this.session, required this.id});

  final Session session;
  final String id;

  @override
  State<ExamScreen> createState() => _ExamScreenState();
}

class _ExamScreenState extends State<ExamScreen> {
  StoredExam? _exam;
  PatientDetails? _patient;
  String? _problem;
  bool _changed = false;

  TalaApi get _api => widget.session.api;

  @override
  void initState() {
    super.initState();
    _api
        .openExam(widget.id)
        .then(
          (exam) => mounted
              ? setState(() {
                  _exam = exam;
                  _patient = exam.summary.patient;
                })
              : null,
          onError: (Object e) => mounted ? setState(() => _problem = e.toString()) : null,
        );
  }

  Future<void> _editPatient() async {
    final saved = await showPatientDialog(context, _api, widget.id, _patient ?? const PatientDetails());
    if (saved == null || !mounted) return;
    setState(() {
      _patient = saved;
      _changed = true;
    });
  }

  Future<void> _delete() async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Supprimer cet examen ?'),
        content: const Text(
          "Il est supprimé sur les ordinateurs, le serveur de l'hôpital et leurs sauvegardes. Ce ne peut pas être annulé."
          " TALA Central garde ce qu'il a déjà reçu, sans le nom de la patiente.",
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Annuler')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Supprimer')),
        ],
      ),
    );
    if (sure != true || !mounted) return;
    try {
      await _api.deleteExam(widget.id);
      if (mounted) Navigator.pop(context, true);
    } on TalaApiException catch (e) {
      if (mounted) setState(() => _problem = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final exam = _exam;
    final c = context.tala;
    const gap = SizedBox(height: 16);
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (popped, _) => popped ? null : Navigator.pop(context, _changed),
      child: Scaffold(
        appBar: AppBar(
          title: Text(exam == null ? 'Examen' : 'Examen du ${frenchDate(exam.summary.at)}'),
          actions: [
            if (exam != null && (widget.session.account?.isAdministrator ?? false))
              IconButton(tooltip: 'Supprimer cet examen', onPressed: _delete, icon: const Icon(Icons.delete_outline)),
          ],
        ),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 900),
            child: ListView(
              padding: const EdgeInsets.all(20),
              children: [
                if (_problem != null) Text(_problem!, style: TextStyle(color: c.errInk)),
                if (exam == null && _problem == null) const Center(child: CircularProgressIndicator()),
                if (exam != null) ...[
                  SectionCard(
                    title: 'Patiente',
                    child: Wrap(
                      spacing: 12,
                      runSpacing: 8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        Text(_patient!.known ? _patient!.label : 'Non identifiée', style: const TextStyle(fontSize: 16)),
                        TextButton(onPressed: _editPatient, child: Text(_patient!.known ? 'Corriger' : 'Ajouter')),
                      ],
                    ),
                  ),
                  gap,
                  if (exam.summary.study.isNotEmpty) ...[OutcomeCard(api: _api, exam: exam.summary, onSaved: () => _changed = true), gap],
                  if (exam.problems.isNotEmpty) ...[
                    ErrorNotice(message: "Certains fichiers n'ont pas pu être lus :", files: exam.problems),
                    gap,
                  ],
                  SectionCard(
                    title: "Résultat de l'analyse",
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        for (final b in exam.breasts) BreastVerdict(breast: b, evaluation: exam.evaluation),
                        Text(
                          "Les images ne sont pas gardées par TALA Health : elles restent dans l'archive de l'hôpital.",
                          style: TextStyle(fontSize: 13, color: c.text2),
                        ),
                      ],
                    ),
                  ),
                  gap,
                  SectionCard(
                    title: 'Chaque vue',
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        for (final v in exam.views)
                          Padding(
                            padding: const EdgeInsets.only(bottom: 8),
                            child: Text(
                              '${v.view.isEmpty ? v.name : v.view} : ${v.cancer > exam.evaluation.threshold ? "au-dessus" : "en dessous"} '
                              "du seuil d'alerte (score ${decimal(v.cancer, 3)})${v.warnings.isEmpty ? '' : '\n${v.warnings.join('\n')}'}",
                            ),
                          ),
                      ],
                    ),
                  ),
                  gap,
                  SectionCard(
                    title: 'Quelle confiance accorder à ce résultat ?',
                    child: ConfidencePanel(evaluation: exam.evaluation),
                  ),
                  gap,
                  Text(
                    'Analysé par ${exam.summary.analysedBy} · ${exam.model}'
                    '${exam.modelVersion.isEmpty ? '' : ', modèle ${exam.modelVersion}'} · Réf. ${exam.summary.reference}',
                    style: TextStyle(fontSize: 13, color: c.text2),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
