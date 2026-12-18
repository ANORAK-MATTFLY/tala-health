import 'package:flutter/material.dart';

import '../../core/settings.dart';
import '../../core/theme.dart';
import '../../core/wording.dart';
import '../breast/data/tala_api.dart';
import '../breast/presentation/widgets/dialogs.dart';
import 'account_page.dart';
import 'session.dart';

/// Anyone creates their own account, then is signed in. [first]: this computer's first start, where it is the
/// administrator's. Otherwise it is a doctor's, if the hospital has a licence; the server decides and says why not.
class RegisterScreen extends StatefulWidget {
  const RegisterScreen({super.key, required this.settings, required this.session, this.first = false, this.onBack});

  final ServerSettings settings;
  final Session session;
  final bool first;

  /// Back to the login screen; null on the first start, where there is no account yet.
  final VoidCallback? onBack;

  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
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
            ? pinsDiffer
            : null;
    setState(() {
      _message = problem;
      _busy = problem == null;
    });
    if (problem != null) return;
    String? failure;
    try {
      await widget.session.register(_name.text.trim(), _pin.text);
      widget.settings.local?.setupNeeded = false; // signing out leads to the login screen from now on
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
      Text(widget.first ? firstAccount : newAccount, textAlign: TextAlign.center, style: TextStyle(color: c.text2)),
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
          controller: _pinAgain, focusNode: _pinAgainFocus, label: pinAgain, onSubmitted: _create),
      if (_message != null) ...[
        const SizedBox(height: 14),
        Text(_message!, style: TextStyle(color: c.errInk)),
      ],
      const SizedBox(height: 20),
      FilledButton(onPressed: _busy ? null : _create, child: Text(_busy ? 'Création…' : 'Créer le compte')),
      const SizedBox(height: 6),
      if (widget.onBack != null)
        TextButton(onPressed: _busy ? null : widget.onBack, child: const Text("J'ai déjà un compte"))
      else
        TextButton(
          onPressed: _busy ? null : () => showSettingsDialog(context, widget.settings),
          child: const Text("Utiliser plutôt un serveur de l'hôpital"),
        ),
      const SizedBox(height: 6),
      Text(
          widget.first
              ? 'Notez ce code : il sera demandé à chaque ouverture. Les images restent sur cet ordinateur et ne sont pas conservées.'
              : 'Notez ce code : il sera demandé à chaque ouverture.',
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 12, color: c.text2)),
    ]);
  }
}
