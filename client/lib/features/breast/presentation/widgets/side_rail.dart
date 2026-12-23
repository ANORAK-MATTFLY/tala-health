import 'package:flutter/material.dart';

import '../../../../core/logo.dart';
import '../../../../core/theme.dart';
import '../../../account/account_dialogs.dart';
import '../../../account/session.dart';
import '../../../help/help_dialog.dart';
import '../../../release_notes/release_notes_dialog.dart';

/// The parts of the app the rail leads to.
enum Section { analyse, history }

/// The rail on the left: the logo, the parts of the app, then the account and the settings.
/// [compact] shows icons only, for a narrow window.
class SideRail extends StatelessWidget {
  const SideRail({
    super.key,
    required this.session,
    required this.section,
    required this.onSection,
    required this.onHelp,
    required this.onSettings,
    required this.onSignOut,
    required this.onCentral,
    required this.compact,
  });

  final Session session;
  final Section section;
  final ValueChanged<Section> onSection;
  final VoidCallback onHelp, onSettings, onSignOut, onCentral;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      width: compact ? 64 : 208,
      decoration: BoxDecoration(
        color: c.surface,
        border: Border(right: BorderSide(color: c.border)),
      ),
      child: LayoutBuilder(
        builder: (context, box) => SingleChildScrollView(
          padding: EdgeInsets.symmetric(horizontal: compact ? 8 : 16, vertical: 20),
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: box.maxHeight - 40),
            child: IntrinsicHeight(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Padding(
                    padding: EdgeInsets.only(left: compact ? 8 : 6, bottom: 20),
                    child: FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: Alignment.centerLeft,
                      child: compact ? const TalaMark(size: 32) : const TalaLogo(size: 18),
                    ),
                  ),
                  _Item(
                    Icons.add_photo_alternate_outlined,
                    'Analyser',
                    compact: compact,
                    selected: section == Section.analyse,
                    onTap: () => onSection(Section.analyse),
                  ),
                  _Item(
                    Icons.history,
                    'Historique',
                    compact: compact,
                    selected: section == Section.history,
                    onTap: () => onSection(Section.history),
                  ),
                  _Item(Icons.help_outline, 'Aide', compact: compact, onTap: onHelp),
                  const Spacer(),
                  const SizedBox(height: 16),
                  _AccountMenu(session: session, onCentral: onCentral, compact: compact),
                  _Item(Icons.settings_outlined, 'Réglages', compact: compact, quiet: true, onTap: onSettings),
                  _Item(Icons.logout, 'Se déconnecter', compact: compact, quiet: true, onTap: onSignOut),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _Item extends StatelessWidget {
  const _Item(
    this.icon,
    this.label, {
    required this.compact,
    required this.onTap,
    this.selected = false,
    this.quiet = false,
  });

  final IconData icon;
  final String label;
  final bool compact, selected, quiet;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final ink = selected ? c.accent : (quiet ? c.text2 : c.text);
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Tooltip(
        message: label,
        excludeFromSemantics: !compact,
        child: Material(
          color: selected ? c.accentSoft : Colors.transparent,
          borderRadius: BorderRadius.circular(10),
          child: InkWell(
            borderRadius: BorderRadius.circular(10),
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Row(
                children: [
                  Icon(icon, size: 22, color: ink, semanticLabel: compact ? label : null),
                  if (!compact) ...[
                    const SizedBox(width: 12),
                    Expanded(
                      child: Text(
                        label,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: 15,
                          color: ink,
                          fontWeight: selected ? FontWeight.w600 : FontWeight.w400,
                        ),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Who is signed in, and what they can do about accounts and the app.
class _AccountMenu extends StatelessWidget {
  const _AccountMenu({required this.session, required this.onCentral, required this.compact});

  final Session session;
  final VoidCallback onCentral;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final account = session.account;
    if (account == null) return const SizedBox(); // signing out
    final api = session.api;
    return PopupMenuButton<VoidCallback>(
      tooltip: '${account.name}, ${account.role.label}',
      onSelected: (open) => open(),
      itemBuilder: (_) => [
        PopupMenuItem(value: () => showOwnPinDialog(context, api), child: const Text('Changer mon code PIN')),
        if (account.isAdministrator) ...[
          PopupMenuItem(value: () => showAccountsDialog(context, api), child: const Text('Gérer les comptes')),
          PopupMenuItem(value: () => showLogDialog(context, api), child: const Text('Journal des accès')),
          PopupMenuItem(value: onCentral, child: const Text('TALA Central')),
          PopupMenuItem(value: () => showHelpRequestDialog(context, api), child: const Text("Demander de l'aide")),
        ],
        PopupMenuItem(value: () => showReleaseNotes(context), child: const Text('Notes de version')),
      ],
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            Icon(Icons.account_circle_outlined, size: 22, color: c.text2),
            if (!compact) ...[
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      account.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                    ),
                    Text(
                      account.role.label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 12, color: c.text2),
                    ),
                  ],
                ),
              ),
              Icon(Icons.expand_more, size: 18, color: c.text2),
            ],
          ],
        ),
      ),
    );
  }
}
