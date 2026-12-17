import 'package:flutter/material.dart';

import '../../../../core/logo.dart';
import '../../../../core/theme.dart';
import '../../../account/account_dialogs.dart';
import '../../../account/session.dart';
import '../../../history/history_screen.dart';
import '../../../release_notes/release_notes_dialog.dart';

/// The bar at the top: the account, the logo, settings and help.
class HomeHeader extends StatelessWidget {
  const HomeHeader({
    super.key,
    required this.session,
    required this.onHelp,
    required this.onSettings,
    required this.onSignOut,
    required this.onCentral,
  });

  final VoidCallback onHelp, onSettings, onSignOut, onCentral;
  final Session session;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      height: 64,
      padding: const EdgeInsets.symmetric(horizontal: 16),
      decoration: BoxDecoration(color: c.surface, border: Border(bottom: BorderSide(color: c.border))),
      child: Row(children: [
        SizedBox(
          width: 144,
          child: _AccountMenu(session: session, onCentral: onCentral),
        ),
        const Expanded(child: FittedBox(fit: BoxFit.scaleDown, child: TalaLogo())),
        SizedBox(
          width: 192,
          child: Row(mainAxisAlignment: MainAxisAlignment.end, children: [
            IconButton(tooltip: 'Historique', onPressed: () => Navigator.push(context, MaterialPageRoute<void>(builder: (_) => HistoryScreen(session: session))), icon: const Icon(Icons.history)),
            IconButton(tooltip: 'Réglages', onPressed: onSettings, icon: const Icon(Icons.settings_outlined)),
            IconButton(tooltip: 'Aide', onPressed: onHelp, icon: Icon(Icons.help_outline, color: c.accent)),
            IconButton(tooltip: 'Se déconnecter', onPressed: onSignOut, icon: const Icon(Icons.logout)),
          ]),
        ),
      ]),
    );
  }
}

/// Who is signed in, and what they can do about accounts and the app.
class _AccountMenu extends StatelessWidget {
  const _AccountMenu({required this.session, required this.onCentral});

  final Session session;
  final VoidCallback onCentral;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final account = session.account;
    if (account == null) return const SizedBox(); // signing out
    final api = session.api;
    return PopupMenuButton<VoidCallback>(
      tooltip: '${account.name}, ${account.role.label}',
      position: PopupMenuPosition.under,
      onSelected: (open) => open(),
      itemBuilder: (_) => [
        PopupMenuItem(value: () => showOwnPinDialog(context, api), child: const Text('Changer mon code PIN')),
        if (account.isAdministrator) ...[
          PopupMenuItem(value: () => showAccountsDialog(context, api), child: const Text('Gérer les comptes')),
          PopupMenuItem(value: () => showLogDialog(context, api), child: const Text('Journal des accès')),
          PopupMenuItem(value: onCentral, child: const Text('TALA Central')),
        ],
        PopupMenuItem(value: () => showReleaseNotes(context), child: const Text('Notes de version')),
      ],
      child: Row(children: [
        Expanded(
          child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(account.name,
                maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
            Text(account.role.label,
                maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 12, color: c.text2)),
          ]),
        ),
        Icon(Icons.expand_more, size: 18, color: c.text2),
      ]),
    );
  }
}
