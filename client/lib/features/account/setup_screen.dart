import 'package:flutter/material.dart';

import '../../core/settings.dart';
import '../../core/theme.dart';
import '../breast/data/tala_api.dart';
import '../breast/presentation/widgets/dialogs.dart';
import 'account_page.dart';
import 'session.dart';

/// First start on this computer: create the first account, an administrator.
class SetupScreen extends StatefulWidget {
  const SetupScreen({super.key, required this.settings, required this.session});

  final ServerSettings settings;
  final Session session;

  @override
  State<SetupScreen> createState() => _SetupScreenState();
}

class _SetupScreenState extends State<SetupScreen> {
  final _name = TextEditingController();
  final _pin = TextEditingController();
  final _pinAgain = TextEditingController();
  final _pinFocus = FocusNode();
  final _pinAgainFocus = FocusNode();
  String? _message;
  bool _busy = false;

  @override
  void dispose() {
    for (final c in [_name, _pin, _pinAgain]) {
      c.dispose();
    }
    _pinFocus.dispose();
    _pinAgainFocus.dispose();
    super.dispose();
  }

  Future<void> _create() async {
    if (_busy) return;
    final problem = _name.text.trim().isEmpty || _pin.text.length != 4
        ? 'Indiquez votre nom et un code PIN de 4 chiffres.'
        : _pin.text != _pinAgain.text
            ? 'Les deux codes PIN sont différents.'
            : null;
    setState(() {
      _message = problem;
      _busy = problem == null;
    });
    if (problem != null) return;
    final local = widget.settings.local!;
    String? failure;
    try {
      await widget.session.createFirstAccount(_name.text.trim(), _pin.text);
      local.setupNeeded = false; // signing out leads to the login screen from now on
    } on TalaApiException catch (e) {
      failure = e.message;
    }
    if (!mounted) return; // signed in: the home screen has replaced this one
    setState(() {
      _busy = false;
      _message = failure;
    });
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return AccountPage(children: [
      Text('Bienvenue. Créez votre compte. Vous serez administrateur : vous pourrez ensuite ajouter vos collègues.',
          textAlign: TextAlign.center, style: TextStyle(color: c.text2)),
      const SizedBox(height: 24),
      NameField(controller: _name, next: _pinFocus),
      const SizedBox(height: 14),
      PinField(
          controller: _pin,
          focusNode: _pinFocus,
          label: 'Choisissez un code PIN (4 chiffres)',
          onSubmitted: _pinAgainFocus.requestFocus),
      const SizedBox(height: 14),
      PinField(
          controller: _pinAgain, focusNode: _pinAgainFocus, label: 'Le même code PIN, encore une fois', onSubmitted: _create),
      if (_message != null) ...[
        const SizedBox(height: 14),
        Text(_message!, style: TextStyle(color: c.errInk)),
      ],
      const SizedBox(height: 20),
      FilledButton(onPressed: _busy ? null : _create, child: Text(_busy ? 'Création…' : 'Créer le compte')),
      const SizedBox(height: 6),
      TextButton(
        onPressed: _busy ? null : () => showSettingsDialog(context, widget.settings),
        child: const Text("Utiliser plutôt un serveur de l'hôpital"),
      ),
      const SizedBox(height: 6),
      Text("Notez ce code : il sera demandé à chaque ouverture. Les images restent sur cet ordinateur et ne sont pas conservées.",
          textAlign: TextAlign.center, style: TextStyle(fontSize: 12, color: c.text2)),
    ]);
  }
}
