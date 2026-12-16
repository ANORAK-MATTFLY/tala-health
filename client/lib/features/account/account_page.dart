import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/logo.dart';

/// The small centred card shown before signing in.
class AccountPage extends StatelessWidget {
  const AccountPage({super.key, required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Scaffold(
        body: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 400),
              child: Card(
                child: Padding(
                  padding: const EdgeInsets.all(28),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    const FittedBox(fit: BoxFit.scaleDown, child: TalaLogo()),
                    const SizedBox(height: 8),
                    ...children,
                  ]),
                ),
              ),
            ),
          ),
        ),
      );
}

class NameField extends StatelessWidget {
  const NameField({super.key, required this.controller, required this.next, this.label = 'Votre nom'});

  final TextEditingController controller;
  final FocusNode next;
  final String label;

  @override
  Widget build(BuildContext context) => TextField(
        controller: controller,
        autofocus: true,
        autocorrect: false,
        enableSuggestions: false,
        textInputAction: TextInputAction.next,
        decoration: InputDecoration(labelText: label, border: const OutlineInputBorder()),
        onSubmitted: (_) => next.requestFocus(),
      );
}

class PinField extends StatelessWidget {
  const PinField({super.key, required this.controller, required this.focusNode, required this.label, required this.onSubmitted});

  final TextEditingController controller;
  final FocusNode focusNode;
  final String label;
  final VoidCallback onSubmitted;

  @override
  Widget build(BuildContext context) => TextField(
        controller: controller,
        focusNode: focusNode,
        obscureText: true,
        keyboardType: TextInputType.number,
        inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(4)],
        decoration: InputDecoration(labelText: label, border: const OutlineInputBorder()),
        onSubmitted: (_) => onSubmitted(),
      );
}
