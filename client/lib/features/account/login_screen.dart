import 'package:flutter/material.dart';

import '../../core/settings.dart';
import '../../core/theme.dart';
import '../breast/data/tala_api.dart';
import '../breast/presentation/widgets/dialogs.dart';
import 'account_page.dart';
import 'register_screen.dart';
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
  bool _registering = false;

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
      setState(() => _message = 'Indiquez votre nom et les 4 chiffres de votre code PIN.');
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
    if (_registering) {
      return RegisterScreen(
          settings: widget.settings,
          session: widget.session,
          onBack: () => setState(() {
                _registering = false;
                _message = null;
              }));
    }
    final c = context.tala;
    final local = widget.settings.useLocal && widget.settings.hospitalServer == null;
    return AccountPage(children: [
      Text('Connectez-vous à votre compte pour lancer une analyse.',
          textAlign: TextAlign.center, style: TextStyle(color: c.text2)),
      const SizedBox(height: 24),
      NameField(controller: _name, next: _pinFocus),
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
      OutlinedButton(
        onPressed: _busy ? null : () => setState(() => _registering = true),
        child: const Text('Créer un compte'),
      ),
      const SizedBox(height: 6),
      TextButton(
        onPressed: _busy ? null : _openSettings,
        child: Text(local ? 'Utiliser un autre serveur' : 'Changer de serveur'),
      ),
      const SizedBox(height: 6),
      Text(
          'Code PIN oublié ? Demandez à un administrateur de TALA Health dans votre hôpital.',
          textAlign: TextAlign.center,
          style: TextStyle(fontSize: 12, color: c.text2)),
    ]);
  }
}
