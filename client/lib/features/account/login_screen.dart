import 'package:flutter/material.dart';

import '../../core/settings.dart';
import '../../core/theme.dart';
import '../breast/data/tala_api.dart';
import '../breast/presentation/widgets/dialogs.dart';
import 'account_page.dart';
import 'session.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key, required this.settings, required this.session});

  final ServerSettings settings;
  final Session session;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _name = TextEditingController();
  final _pin = TextEditingController();
  final _pinFocus = FocusNode();
  late String? _message = widget.session.notice;
  bool _busy = false;

  @override
  void dispose() {
    _name.dispose();
    _pin.dispose();
    _pinFocus.dispose();
    super.dispose();
  }

  Future<void> _signIn() async {
    if (_busy) return;
    if (_name.text.trim().isEmpty || _pin.text.length != 4) {
      setState(() => _message = "Indiquez le nom de l'hôpital et les 4 chiffres du code PIN.");
      return;
    }
    setState(() {
      _busy = true;
      _message = null;
    });
    String? failure;
    try {
      await widget.session.signIn(_name.text.trim(), _pin.text);
    } on TalaApiException catch (e) {
      failure = e.message;
    }
    if (!mounted) return; // signed in: the home screen has replaced this one
    setState(() {
      _busy = false;
      _message = failure;
    });
  }

  Future<void> _openSettings() async {
    if (await showSettingsDialog(context, widget.settings) && mounted) setState(() => _message = null);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final local = widget.settings.useLocal && widget.settings.hospitalServer == null;
    return AccountPage(children: [
      Text('Connectez-vous au compte de votre hôpital pour lancer une analyse.',
          textAlign: TextAlign.center, style: TextStyle(color: c.text2)),
      const SizedBox(height: 24),
      HospitalNameField(controller: _name, next: _pinFocus),
      const SizedBox(height: 14),
      PinField(controller: _pin, focusNode: _pinFocus, label: 'Code PIN (4 chiffres)', onSubmitted: _signIn),
      if (_message != null) ...[
        const SizedBox(height: 14),
        Text(_message!, style: TextStyle(color: c.errInk)),
      ],
      const SizedBox(height: 20),
      FilledButton(
        onPressed: _busy ? null : _signIn,
        child: Text(_busy ? 'Connexion…' : 'Se connecter'),
      ),
      const SizedBox(height: 6),
      TextButton(
        onPressed: _busy ? null : _openSettings,
        child: Text(local ? 'Utiliser un autre serveur' : 'Changer de serveur'),
      ),
      const SizedBox(height: 6),
      Text(
          local
              ? 'Code PIN oublié ? Contactez la personne qui a installé TALA Health.'
              : "Pas de compte, ou code PIN oublié ? Contactez l'administrateur du serveur TALA.",
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 12, color: c.text2)),
    ]);
  }
}
