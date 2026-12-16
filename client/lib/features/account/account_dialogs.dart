import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../breast/data/tala_api.dart';
import 'account.dart';
import 'account_page.dart';

Future<void> showOwnPinDialog(BuildContext context, TalaApi api) async {
  final changed = await showDialog<bool>(
    context: context,
    builder: (_) => _PinDialog(
      title: 'Changer mon code PIN',
      askCurrent: true,
      save: (current, pin) => api.changeOwnPin(current, pin),
    ),
  );
  if (changed == true && context.mounted) {
    ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Votre code PIN est changé.')));
  }
}

Future<void> showAccountsDialog(BuildContext context, TalaApi api) =>
    showDialog(context: context, builder: (_) => _AccountsDialog(api));

Future<void> showLogDialog(BuildContext context, TalaApi api) =>
    showDialog(context: context, builder: (_) => _LogDialog(api));

/// A form that stays open, with the reason, when the server refuses. Closes with true once saved.
class _FormDialog extends StatefulWidget {
  const _FormDialog({required this.title, required this.fields, required this.problem, required this.save});

  final String title;
  final List<Widget> fields;

  /// What is missing, checked before calling the server.
  final String? Function() problem;
  final Future<void> Function() save;

  @override
  State<_FormDialog> createState() => _FormDialogState();
}

class _FormDialogState extends State<_FormDialog> {
  String? _message;
  bool _busy = false;

  Future<void> _save() async {
    final problem = widget.problem();
    setState(() {
      _message = problem;
      _busy = problem == null;
    });
    if (problem != null) return;
    try {
      await widget.save();
      if (mounted) Navigator.pop(context, true);
    } on TalaApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _message = e.message;
      });
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: Text(widget.title),
        content: SizedBox(
          width: 380,
          child: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              const SizedBox(height: 6),
              for (final field in widget.fields) Padding(padding: const EdgeInsets.only(bottom: 14), child: field),
              if (_message != null) Text(_message!, style: TextStyle(color: context.tala.errInk)),
            ]),
          ),
        ),
        actions: [
          TextButton(onPressed: _busy ? null : () => Navigator.pop(context), child: const Text('Annuler')),
          FilledButton(onPressed: _busy ? null : _save, child: const Text('Enregistrer')),
        ],
      );
}

class _PinDialog extends StatefulWidget {
  const _PinDialog({required this.title, required this.save, this.askCurrent = false});

  final String title;
  final bool askCurrent;
  final Future<void> Function(String current, String pin) save;

  @override
  State<_PinDialog> createState() => _PinDialogState();
}

class _PinDialogState extends State<_PinDialog> {
  final _current = TextEditingController(), _pin = TextEditingController(), _again = TextEditingController();
  final _currentFocus = FocusNode(), _pinFocus = FocusNode(), _againFocus = FocusNode();

  @override
  void dispose() {
    for (final c in [_current, _pin, _again]) {
      c.dispose();
    }
    for (final f in [_currentFocus, _pinFocus, _againFocus]) {
      f.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => _FormDialog(
        title: widget.title,
        fields: [
          if (widget.askCurrent)
            PinField(
                controller: _current, focusNode: _currentFocus, label: 'Code PIN actuel', onSubmitted: _pinFocus.requestFocus),
          PinField(
              controller: _pin, focusNode: _pinFocus, label: 'Nouveau code PIN (4 chiffres)', onSubmitted: _againFocus.requestFocus),
          PinField(
              controller: _again, focusNode: _againFocus, label: 'Le même code PIN, encore une fois', onSubmitted: () {}),
        ],
        problem: () => _pinProblem(_pin, _again) ??
            (widget.askCurrent && _current.text.length != 4 ? 'Indiquez votre code PIN actuel.' : null),
        save: () => widget.save(_current.text, _pin.text),
      );
}

String? _pinProblem(TextEditingController pin, TextEditingController again) => pin.text.length != 4
    ? 'Le code PIN doit avoir 4 chiffres.'
    : pin.text != again.text
        ? 'Les deux codes PIN sont différents.'
        : null;

class _NewAccountDialog extends StatefulWidget {
  const _NewAccountDialog(this.api);

  final TalaApi api;

  @override
  State<_NewAccountDialog> createState() => _NewAccountDialogState();
}

class _NewAccountDialogState extends State<_NewAccountDialog> {
  final _name = TextEditingController(), _pin = TextEditingController(), _again = TextEditingController();
  final _pinFocus = FocusNode(), _againFocus = FocusNode();
  Role _role = Role.doctor;

  @override
  void dispose() {
    for (final c in [_name, _pin, _again]) {
      c.dispose();
    }
    _pinFocus.dispose();
    _againFocus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => _FormDialog(
        title: 'Nouveau compte',
        fields: [
          NameField(controller: _name, next: _pinFocus, label: 'Nom de la personne'),
          PinField(controller: _pin, focusNode: _pinFocus, label: 'Code PIN (4 chiffres)', onSubmitted: _againFocus.requestFocus),
          PinField(
              controller: _again, focusNode: _againFocus, label: 'Le même code PIN, encore une fois', onSubmitted: () {}),
          RadioGroup<Role>(
            groupValue: _role,
            onChanged: (role) => setState(() => _role = role!),
            child: Column(children: [
              for (final role in Role.values)
                RadioListTile(
                  value: role,
                  contentPadding: EdgeInsets.zero,
                  title: Text(role.label),
                  subtitle: Text(role.description),
                ),
            ]),
          ),
          Text('La personne pourra changer son code PIN après sa première connexion.',
              style: TextStyle(fontSize: 12, color: context.tala.text2)),
        ],
        problem: () => _name.text.trim().isEmpty ? 'Indiquez le nom de la personne.' : _pinProblem(_pin, _again),
        save: () => widget.api.addAccount(_name.text.trim(), _pin.text, _role),
      );
}

/// Loads a list from the server, and shows it, why it cannot be shown, or that it is coming.
class _Loaded<T> extends StatelessWidget {
  const _Loaded({required this.future, required this.builder});

  final Future<List<T>> future;
  final Widget Function(List<T> items) builder;

  @override
  Widget build(BuildContext context) => FutureBuilder(
        future: future,
        builder: (context, snapshot) {
          if (snapshot.hasError) {
            return Center(child: Text('${snapshot.error}', style: TextStyle(color: context.tala.errInk)));
          }
          return snapshot.hasData ? builder(snapshot.data!) : const Center(child: CircularProgressIndicator());
        },
      );
}

class _AccountsDialog extends StatefulWidget {
  const _AccountsDialog(this.api);

  final TalaApi api;

  @override
  State<_AccountsDialog> createState() => _AccountsDialogState();
}

class _AccountsDialogState extends State<_AccountsDialog> {
  late Future<List<ManagedAccount>> _accounts = widget.api.accounts();
  String? _message;

  void _reload() {
    if (!mounted) return;
    setState(() {
      _accounts = widget.api.accounts();
    });
  }

  Future<void> _change(Future<void> Function() change) async {
    String? failure;
    try {
      await change();
    } on TalaApiException catch (e) {
      failure = e.message;
    }
    if (mounted) setState(() => _message = failure);
    _reload();
  }

  Future<void> _open(Widget dialog) async {
    if (await showDialog<bool>(context: context, builder: (_) => dialog) == true) _reload();
  }

  Widget _row(ManagedAccount a) {
    final api = widget.api;
    final other = a.isAdministrator ? Role.doctor : Role.administrator;
    return ListTile(
      contentPadding: EdgeInsets.zero,
      title: Text(a.name),
      subtitle: Text([a.role.label, if (!a.active) 'fermé', if (a.locked) 'bloqué : codes PIN incorrects'].join(' · ')),
      trailing: PopupMenuButton<VoidCallback>(
        tooltip: 'Modifier ${a.name}',
        onSelected: (action) => action(),
        itemBuilder: (_) => [
          PopupMenuItem(
            value: () => _open(_PinDialog(
                title: 'Nouveau code PIN pour ${a.name}', save: (_, pin) => api.changeAccount(a.id, pin: pin))),
            child: Text(a.locked ? 'Débloquer avec un nouveau code PIN' : 'Nouveau code PIN'),
          ),
          PopupMenuItem(
            value: () => _change(() => api.changeAccount(a.id, role: other)),
            child: Text('Passer ${other.label.toLowerCase()}'),
          ),
          PopupMenuItem(
            value: () => _change(() => api.changeAccount(a.id, active: !a.active)),
            child: Text(a.active ? 'Fermer le compte' : 'Rouvrir le compte'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: const Text('Comptes'),
        content: SizedBox(
          width: 480,
          height: 420,
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (_message != null) Text(_message!, style: TextStyle(color: context.tala.errInk)),
            Expanded(
              child: _Loaded(
                future: _accounts,
                builder: (accounts) => ListView(children: [for (final a in accounts) _row(a)]),
              ),
            ),
          ]),
        ),
        actions: [
          TextButton(onPressed: () => _open(_NewAccountDialog(widget.api)), child: const Text('Nouveau compte')),
          FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Fermer')),
        ],
      );
}

class _LogDialog extends StatefulWidget {
  const _LogDialog(this.api);

  final TalaApi api;

  @override
  State<_LogDialog> createState() => _LogDialogState();
}

class _LogDialogState extends State<_LogDialog> {
  late final _entries = widget.api.log();

  static String _two(int n) => '$n'.padLeft(2, '0');

  static String _when(DateTime t) => '${_two(t.day)}/${_two(t.month)}/${t.year} à ${_two(t.hour)}:${_two(t.minute)}';

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: const Text('Journal des accès'),
        content: SizedBox(
          width: 560,
          height: 460,
          child: _Loaded(
            future: _entries,
            builder: (entries) => ListView.builder(
              itemCount: entries.length,
              itemBuilder: (_, i) {
                final e = entries[i];
                return ListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text([e.who, e.action, if (e.about.isNotEmpty) e.about].join(' · ')),
                  subtitle: Text([_when(e.at), if (e.computer.isNotEmpty) 'poste ${e.computer}'].join(' · ')),
                );
              },
            ),
          ),
        ),
        actions: [FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Fermer'))],
      );
}
