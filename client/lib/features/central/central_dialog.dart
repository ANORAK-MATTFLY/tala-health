import 'dart:convert';

import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../breast/data/tala_api.dart';
import 'central.dart';

/// For administrators: the hospital's connection to TALA Central, its licence, and what may be sent.
Future<void> showCentralDialog(BuildContext context, TalaApi api) =>
    showDialog(context: context, builder: (_) => _CentralDialog(api));

class _CentralDialog extends StatefulWidget {
  const _CentralDialog(this.api);

  final TalaApi api;

  @override
  State<_CentralDialog> createState() => _CentralDialogState();
}

class _CentralDialogState extends State<_CentralDialog> {
  final _address = TextEditingController(), _code = TextEditingController();
  CentralState? _state;
  String? _message;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _do(widget.api.central);
  }

  @override
  void dispose() {
    _address.dispose();
    _code.dispose();
    super.dispose();
  }

  Future<void> _do(Future<CentralState> Function() call) async {
    setState(() {
      _busy = true;
      _message = null;
    });
    CentralState? state;
    String? failure;
    try {
      state = await call();
    } on TalaApiException catch (e) {
      failure = e.message;
    }
    if (!mounted) return;
    setState(() {
      _busy = false;
      _state = state ?? _state;
      _message = failure;
    });
  }

  Future<void> _loadLicence() async {
    final file = await openFile(confirmButtonText: 'Charger');
    if (file == null) return;
    final bytes = await file.readAsBytes();
    // Anything else than a licence is refused by the server; this only avoids sending it a large file.
    await _do(() => widget.api.changeCentral({'licence': latin1.decode(bytes.take(5000).toList())}));
  }

  Future<void> _disconnect() async {
    final sure = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Se déconnecter de TALA Central ?'),
        content: const Text('TALA Health continue de fonctionner. Ce qui attend d\'être envoyé sera supprimé, et il faudra un nouveau code '
            'pour se reconnecter.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Annuler')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Déconnecter')),
        ],
      ),
    );
    if (sure == true && mounted) await _do(widget.api.disconnectCentral);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final state = _state;
    return AlertDialog(
      title: const Text('TALA Central'),
      content: SizedBox(
        width: 480,
        child: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text("Le serveur de l'équipe TALA. Facultatif : il reçoit des chiffres sur les examens, sans rien qui identifie les patientes, "
                'et envoie la licence.', style: TextStyle(fontSize: 13, color: c.text2)),
            const SizedBox(height: 16),
            if (state == null && _busy) const Center(child: CircularProgressIndicator()),
            if (state != null) ...state.connected ? _connected(state) : _notConnected(),
            if (state != null) ..._licence(state),
            if (_message != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(_message!, style: TextStyle(color: c.errInk))),
          ]),
        ),
      ),
      actions: [
        if (state?.connected ?? false) TextButton(onPressed: _busy ? null : _disconnect, child: const Text('Se déconnecter')),
        FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Fermer')),
      ],
    );
  }

  List<Widget> _notConnected() => [
        TextField(
          controller: _address,
          autocorrect: false,
          decoration: const InputDecoration(labelText: 'Adresse', hintText: 'https://…', border: OutlineInputBorder()),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: _code,
          autocorrect: false,
          decoration: const InputDecoration(labelText: "Code donné par l'équipe TALA", border: OutlineInputBorder()),
        ),
        const SizedBox(height: 12),
        FilledButton(
          onPressed: _busy ? null : () => _do(() => widget.api.connectCentral(_address.text.trim(), _code.text.trim())),
          child: Text(_busy ? 'Connexion…' : 'Connecter cet hôpital'),
        ),
      ];

  List<Widget> _connected(CentralState s) {
    final c = context.tala;
    return [
      Text('Connecté : ${s.hospital}', style: const TextStyle(fontWeight: FontWeight.w600)),
      if (s.lastSync != null) Text('Dernier contact : ${shortDate(s.lastSync!)}', style: TextStyle(color: c.text2)),
      if (s.waiting > 0) Text("En attente d'envoi : ${s.waiting}", style: TextStyle(color: c.text2)),
      if (s.problem.isNotEmpty) Text(s.problem, style: TextStyle(color: c.errInk)),
      if (s.newVersion != null) ...[
        const SizedBox(height: 10),
        Text('La version ${s.newVersion} est disponible (ici : ${s.version}). ${s.newVersionNotes}'),
      ],
      const SizedBox(height: 10),
      SwitchListTile(
        contentPadding: EdgeInsets.zero,
        value: s.imagesAccepted && s.imagesAllowed,
        onChanged: _busy || !s.imagesAllowed ? null : (v) => _do(() => widget.api.changeCentral({'images_accepted': v})),
        title: const Text("Permettre l'envoi d'images anonymisées"),
        subtitle: Text(s.imagesAllowed
            ? 'Le médecin choisit pour chaque examen, avec l\'accord de la patiente.'
            : "Pas prévu pour votre hôpital : il faut d'abord un accord avec l'équipe TALA."),
      ),
    ];
  }

  List<Widget> _licence(CentralState s) => [
        const SizedBox(height: 12),
        Text(s.licence == null ? 'Aucune licence.' : 'Licence ${s.licence!.plan}, jusqu\'au ${shortDate(s.licence!.expires)}'
            '${s.licence!.expired ? ' (expirée)' : ''}.'),
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton(onPressed: _busy ? null : _loadLicence, child: const Text('Charger un fichier de licence')),
        ),
      ];
}
