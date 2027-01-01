"""Private delivery of a new result from a trusted, explicitly bound provisioner.

There is deliberately no DOM reader, network client, or model-facing value operation.
A provisioner must obtain the owner's request and implement read-only site reconciliation.
"""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from threading import get_ident

from .effects import effect, key
from .private import Destination
from .receipt_log import evidence, prepare
from .vault import PROVIDER_FAILURES, Keychain, Vault


@dataclass(frozen=True)
class Creation:
    owner: str
    origin: str
    account: str
    project: str
    event: str
    label: str
    field: str
    kind: str = 'api_key'

    def __post_init__(self):
        if not all(
            isinstance(v, str) and v.strip() and v.isprintable() and len(v) <= (100 if k == 'label' else 120)
            for k, v in vars(self).items()
        ):
            raise ValueError('invalid_receipt')


def receive_new(identity, target, document, order, source, *, active, vault=None, item=None,
                display=None, before_issue=None, reconcile_only=False):
    """Call only inside the private boundary with an owner-authorized provisioning connector.

    source.state(order) returns ready / verified / unavailable for this exact request.
    source.create_once(order, deliver) synchronously supplies only the newly issued result.
    No storage retries perform another issuance. The source never gets a vault handle.
    """
    workspace = identity.workspace
    d = Destination(
        order.owner,
        identity.task,
        identity.profile,
        target,
        document,
        order.origin,
        'settings',
        order.kind,
        key(order.account, order.field, order.project),
    )
    if display is None:
        vault = vault or Vault(workspace)
    if display is None and vault.workspace != workspace.resolve():
        return dict(
            success=False,
            creation='not_attempted',
            storage='unavailable',
            current_storage='unavailable',
            label=order.label,
        )
    if display is None:
        ref = item if item is not None else vault.reference(d, identity.device, order.label)
        if item is not None and (not item.valid() or item.scope != key(str(vault.workspace), item.service, item.item)):
            raise ValueError('invalid_reference')
    ledger = identity.prepare_workspace() / 'automations.sqlite3'
    if ledger.is_symlink():
        raise ValueError('unexpected_ledger')
    receipt = key(order.origin, order.account, order.project, order.event)
    bound = key('view', order.owner, order.field, order.kind) if display is not None else key(ref.service, ref.item)
    with closing(sqlite3.connect(ledger, timeout=8)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        prepare(db)
        delivered = False

        def status():
            row = db.execute('SELECT binding,storage FROM private_receipts WHERE id=?', (receipt,)).fetchone()
            if row and row[0] != bound:
                return 'different_destination'
            if row is None:
                return 'not_received'
            known = (
                *PROVIDER_FAILURES,
                'viewed',
                'verified',
                'unconfirmed',
                'not_available',
                'saved_unverified',
                'label_exists',
                'locked',
                'unavailable',
            )
            return row[1] if row[1] in known else 'unconfirmed'

        offline = display is None and item is not None and vault.backend is None
        if (reconcile_only or offline) and status() in ('not_received', 'different_destination'):
            return dict(success=False, creation='not_attempted', storage='unavailable' if offline else 'not_received',
                        current_storage='unavailable' if offline else 'unverified')

        def record(value):
            with db:
                db.execute(
                    'UPDATE private_receipts SET storage=? WHERE id=? AND binding=?', (value, receipt, bound)
                )

        observed_verified = False

        def inspect():
            nonlocal observed_verified
            observed_verified = False
            if status() == 'different_destination':
                return 'destination_changed'
            if not active():
                return 'inactive'
            result = source.state(order)
            if not active():
                return 'inactive'
            if result == 'verified':
                observed_verified = True
                return 'verified'
            if result != 'ready':
                return 'unavailable'
            # Ready means the connector currently has no evidence of creation.
            # Never reinterpret a previous receipt as authorization to issue again.
            if reconcile_only or status() != 'not_received':
                return 'held'
            return 'not_attempted' if display is None and vault.backend is None else 'ready'

        def issue():
            with db:
                db.execute("INSERT INTO private_receipts VALUES(?,?,'unconfirmed')", (receipt, bound))
            if not active():
                return
            writer = get_ident()
            supplied = False
            open_callback = True

            def deliver(event, value, *, masked=False):
                nonlocal supplied, delivered
                if (
                    get_ident() != writer
                    or supplied
                    or not open_callback
                    or event != order.event
                    or not active()
                ):
                    return False
                supplied = True
                if (
                    masked
                    or not isinstance(value, str)
                    or not value.strip()
                    or any(mask in value for mask in ('…', '...', '***', '••', '●●'))
                ):
                    record('not_available')
                    return False
                try:
                    if display is not None:
                        delivered = display(value) is True
                        record('viewed' if delivered else 'unconfirmed')
                        return delivered
                    result = vault.save(ref, value)
                    if item is None and result == 'locked' and active():
                        # At most one more add of this exact in-memory result, never a second create.
                        result = vault.save(ref, value)
                    if result == 'saved':
                        result = (
                            'verified'
                            if vault.can_read_back and vault.apply(ref, lambda local: local == value) == 'used'
                            else 'saved_unverified'
                        )
                    record(
                        result
                        if result in ('verified', 'saved_unverified', 'label_exists', 'locked', *PROVIDER_FAILURES)
                        else 'unavailable'
                    )
                except Exception:
                    record('unconfirmed')
                delivered = status() == 'verified'
                return (
                    delivered
                    and evidence(db, receipt, delivered=True, available=True) == 'verified_at_delivery'
                )

            try:
                if before_issue:
                    before_issue()
                    if not active():
                        return
                source.create_once(order, deliver)
            finally:
                open_callback = False

        try:
            site = effect(
                workspace,
                order.origin,
                order.account,
                'submit',
                order.project,
                order.event,
                active=active,
                inspect=inspect,
                act=issue,
            )['status']
            # The shared effect barrier can return a cached success to a second writer.
            # It prevents replay but isn't fresh proof on this document.
            if site == 'verified' and (not observed_verified or not active()):
                site = 'held'
        except Exception:
            site = 'unconfirmed'
        storage = status()
        if display is not None:
            return dict(success=site == 'verified' and delivered, creation=site,
                        display='viewed' if delivered else 'previously_viewed' if storage == 'viewed' else storage,
                        storage='not_requested', current_storage='not_requested')
        if site == 'not_attempted':
            storage = 'unavailable'
        # storage captures the original handoff, not the continued availability of its label.
        current = 'unavailable' if storage == 'unavailable' else 'unverified'
        if storage == 'verified':
            current = evidence(db, receipt, delivered=delivered, available=vault.backend is not None)
        return dict(
            success=site == 'verified' and current in ('verified_at_delivery', 'not_rechecked'),
            current_storage=current,
            creation=site,
            storage=storage,
            label=order.label,
            **(
                {'location': 'local_keychain'}
                if current == 'verified_at_delivery' and isinstance(vault.backend, Keychain)
                else {}
            ),
        )


def provision(task, order, source, *, vault=None, item=None, display=None, from_tool=False):
    """Standalone integration for trusted site connectors. No default site or account."""
    from .private_session import private_page
    from .continuity import page_status

    spec = dict(origin=order.origin, expect=order.project, account=order.account)
    saving_item = from_tool and item is not None and display is None
    with private_page(task, destination=spec if saving_item else None) as (relay, sid, target):
        with task._state:
            epoch = task.pause_epoch
            # A protected page can reconcile the same result, never issue another one.
            binding = task._private_binding if saving_item else None
            if binding and (binding.account_key != key(order.account) or order.field not in binding.labels):
                return dict(success=False, creation='not_authorized', storage='not_received', current_storage='unverified')

        def current():
            with task._state:
                return task.phase == 'active' and task.pause_epoch == epoch and task.engine.target == target

        status, document = page_status(task, relay, sid, spec)
        try:
            permitted = status == 'verified' and current() and source.authorized(order, task.identity) is True
        except Exception:
            # The connector can include private data in an exception. Never forward its diagnostics.
            permitted = False
        if not permitted or not current():
            return dict(
                success=False, creation='not_authorized', storage='not_received', current_storage='unverified'
            )

        def matches():
            return current() and page_status(task, relay, sid, spec) == (status, document) and current()

        def protect_result():
            from .private_session import _protect
            _protect(task, relay, target, dict(spec, field=order.field))

        def private_view(value):
            # The owner may open the form long after the site issued the result.
            # Check the original document and task when they actually press View.
            return display(lambda show: matches() and show(value))

        return receive_new(task.identity, target, key(*document), order, source, active=matches, vault=vault,
                           item=item, display=private_view if from_tool and display is not None else display,
                           before_issue=protect_result if from_tool else None, reconcile_only=binding is not None)
