import 'dart:async';

import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/wording.dart';
import '../account/session.dart';
import '../breast/data/tala_api.dart';
import '../breast/presentation/widgets/home_texts.dart';
import 'exam_screen.dart';
import 'history.dart';

/// The exams analysed on this computer, newest first, found by the patient's name or number.
class HistoryScreen extends StatefulWidget {
  const HistoryScreen({super.key, required this.session});

  final Session session;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  final _words = TextEditingController();
  Timer? _typing;
  List<ExamSummary> _exams = [];
  int? _next = 0;
  String? _problem;
  String? _onlyHere;
  StudySummary? _study;
  bool _missingOnly = false;
  bool _loading = false;
  int _asked = 0; // only the answer to the last search counts

  TalaApi get _api => widget.session.api;
  bool get _administrator => widget.session.account?.isAdministrator ?? false;

  @override
  void initState() {
    super.initState();
    _load(again: true);
  }

  @override
  void dispose() {
    _typing?.cancel();
    _words.dispose();
    super.dispose();
  }

  Future<void> _load({bool again = false}) async {
    final asked = ++_asked;
    setState(() {
      _loading = true;
      _problem = null;
      _onlyHere = null;
      if (again) {
        _exams = [];
        _next = 0;
      }
    });
    try {
      final page = await _api.exams(words: _words.text, from: _next ?? 0, missing: _missingOnly);
      if (!mounted || asked != _asked) return;
      setState(() {
        _exams = [..._exams, ...page.exams];
        _next = page.next;
        _onlyHere = page.onlyHere;
        _study = page.study;
      });
    } on TalaApiException catch (e) {
      if (mounted && asked == _asked) setState(() => _problem = e.message);
    } finally {
      if (mounted && asked == _asked) setState(() => _loading = false);
    }
  }

  Future<void> _open(ExamSummary exam) async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => ExamScreen(session: widget.session, id: exam.id),
      ),
    );
    if (changed == true && mounted) await _load(again: true);
  }

  Future<void> _deleteOld() async {
    final day = await showDatePicker(
      context: context,
      helpText: 'Supprimer les examens faits avant le',
      firstDate: DateTime(2020),
      lastDate: DateTime.now(),
      initialDate: DateTime.now().subtract(const Duration(days: 365 * 5)),
    );
    if (day == null || !mounted) return;
    final sure = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Supprimer les examens faits avant le ${frenchDate(day.toIso8601String())} ?'),
        content: const Text(
          "Ils sont supprimés sur les ordinateurs, le serveur de l'hôpital et leurs sauvegardes. Ce ne peut pas être annulé."
          " TALA Central garde ce qu'il a déjà reçu, sans le nom de la patiente. "
          "Les images restent dans l'archive de l'hôpital.",
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Annuler')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Supprimer')),
        ],
      ),
    );
    if (sure != true || !mounted) return;
    try {
      final count = await _api.deleteExamsBefore(day);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$count examens supprimés.')));
      await _load(again: true);
    } on TalaApiException catch (e) {
      if (mounted) setState(() => _problem = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    // Inside the home screen, beside the rail: no bar of its own.
    return Material(
      color: Colors.transparent,
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 900),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 40),
            children: [
              ScreenTitle('Historique', actions: [
                if (_administrator)
                  TextButton.icon(
                      onPressed: _deleteOld,
                      icon: const Icon(Icons.delete_outline),
                      label: const Text('Supprimer les anciens')),
              ]),
              TextField(
                controller: _words,
                autofocus: true,
                decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search),
                  hintText: 'Nom ou numéro de la patiente',
                  border: OutlineInputBorder(),
                ),
                onChanged: (_) {
                  _typing?.cancel();
                  _typing = Timer(const Duration(milliseconds: 300), () => _load(again: true));
                },
              ),
              const SizedBox(height: 6),
              Text(
                "Les images ne sont pas gardées : elles restent dans l'archive de l'hôpital.",
                style: TextStyle(fontSize: 13, color: c.text2),
              ),
              const SizedBox(height: 12),
              if (_study case final study?) ...[
                _StudyBanner(study),
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: FilterChip(
                    label: Text('Résultats confirmés à donner (${study.missing})'),
                    selected: _missingOnly,
                    onSelected: (on) {
                      setState(() => _missingOnly = on);
                      _load(again: true);
                    },
                  ),
                ),
              ],
              if (_onlyHere != null) Text(_onlyHere!, style: TextStyle(color: c.warnInk)),
              if (_problem != null) Text(_problem!, style: TextStyle(color: c.errInk)),
              if (!_loading && _problem == null && _exams.isEmpty)
                Text(
                  _missingOnly
                      ? "Tous les examens de l'étude ont leur résultat confirmé."
                      : _words.text.trim().isEmpty
                      ? 'Aucun examen pour le moment.'
                      : 'Aucun examen ne correspond.',
                ),
              for (final exam in _exams) _Row(exam, onTap: () => _open(exam)),
              if (_loading)
                const Padding(
                  padding: EdgeInsets.all(16),
                  child: Center(child: CircularProgressIndicator()),
                ),
              if (!_loading && _next != null && _exams.isNotEmpty) TextButton(onPressed: _load, child: const Text("Plus d'examens")),
            ],
          ),
        ),
      ),
    );
  }
}

/// The study open in the hospital: why every exam of its dates needs its confirmed outcome.
class _StudyBanner extends StatelessWidget {
  const _StudyBanner(this.study);

  final StudySummary study;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: c.accentSoft, borderRadius: BorderRadius.circular(10)),
      child: Text(
        'Étude « ${study.name} », du ${frenchDate(study.start)} au ${frenchDate(study.end)} : ${study.exams} examens, '
        '${study.missing} sans résultat confirmé, ${study.excluded} laissés hors de l\'étude. Pour chaque examen, indiquez ce que '
        'chaque sein s\'est révélé être (biopsie, ou suivi de ${study.followUpMonths} mois).',
      ),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row(this.exam, {required this.onTap});

  final ExamSummary exam;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final result = exam.outcomes.isEmpty
        ? ''
        : exam.outcomes.map((o) => '${o.$1.isEmpty ? 'Image' : 'Sein ${sideName(o.$1)}'} : ${outcomeName(o.$2)}').join(' · ');
    return Card(
      child: ListTile(
        onTap: onTap,
        leading: Icon(
          exam.suspicious ? Icons.warning_amber_rounded : Icons.description_outlined,
          color: exam.suspicious ? c.alertInk : c.text2,
        ),
        title: Text(exam.patient.known ? exam.patient.label : 'Patiente non identifiée'),
        subtitle: Text('${frenchDate(exam.at)} · $result\nPar ${exam.analysedBy} · Réf. ${exam.reference}'),
        isThreeLine: true,
        trailing: exam.outcomeMissing
            ? Chip(label: const Text('Résultat à donner'), backgroundColor: c.warnBg)
            : const Icon(Icons.chevron_right),
      ),
    );
  }
}
