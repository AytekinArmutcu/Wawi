"""
Shared helpers and utilities for the ERP routes.

This package was split out of a single ``helpers.py`` module to keep each
concern in its own file while still offering a single, stable import surface
to the rest of the codebase.

All public names are re-exported here, so existing call sites can continue
to use ``from .helpers import generate_invoice_number`` etc.
"""

from ._state import db, set_database, get_db  # noqa: F401

from .auth import (  # noqa: F401
    DOWNLOAD_SCOPE,
    DOWNLOAD_TOKEN_SECONDS,
    create_download_token,
    JWT_SECRET,
    JWT_ALGORITHM,
    JWT_EXPIRATION_HOURS,
    security,
    create_access_token,
    TOKEN_VERSION,
    token_version,
    verify_password,
    hash_password,
    verify_password_async,
    hash_password_async,
    get_current_user,
)

from .updates import (  # noqa: F401
    CONFIRMATION_GESPERRT,
    INVOICE_GESPERRT,
    INQUIRY_GESPERRT,
    QUOTE_GESCHUETZTE_STATUS,
    QUOTE_GESPERRT,
    assert_status_transition,
    bewahre_serverfelder,
    validiere_gegen,
    bewahre_entnahmen,
    entnahme_bedingung,
    filter_update,
    kunden_artikelnummern_pruefen,
    positionsnotizen_pruefen,
    angebotene_spezifikation_bewahren,
    WARENEINGANG_FELDER,
    ohne_wareneingang,
)

from .permissions import (  # noqa: F401
    MODULE_ACTIONS,
    action_for,
    commission_resolver,
    module_guard,
    permission_flag,
    require_admin,
    require_permission,
    user_has_permission,
)

from .rate_limit import (  # noqa: F401
    LOGIN_MAX_FAILURES,
    LOGIN_MAX_FAILURES_ACCOUNT,
    LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL,
    LOGIN_MAX_FAILURES_IP,
    LOGIN_WINDOW_SECONDS,
    SlidingWindowLimiter,
    client_ip,
    konto_herkunft,
    login_account_global_limiter,
    login_account_limiter,
    login_ip_limiter,
    login_sperren_aufheben,
    password_change_limiter,
    smtp_test_limiter,
)

from .business import (  # noqa: F401
    calculate_due_date,
    get_skonto_config,
    calculate_commission,
    zahlungsart_text,
    zahlungsziel_tage,
)

from .numbering import (  # noqa: F401
    _DEFAULT_NUMBER_SEQUENCES,
    _get_number_config,
    _format_number,
    invalidate_number_sequence_cache,
    generate_invoice_number,
    generate_credit_note_number,
    generate_storno_number,
    generate_dunning_number,
    generate_shipment_number,
    generate_packing_list_number,
    generate_receipt_number,
    generate_delivery_note_number,
    generate_customer_number,
    generate_interessent_number,
    generate_supplier_number,
    generate_variant_article_number,
    generate_inquiry_number,
    generate_quote_number,
    generate_order_number,
    generate_confirmation_number,
    generate_purchase_inquiry_number,
    generate_purchase_order_number,
    generate_purchase_quote_number,
    generate_project_number,
)

from .entities import (  # noqa: F401
    prepare_customer_for_mongo,
    prepare_supplier_for_mongo,
    parse_customer_from_mongo,
    parse_supplier_from_mongo,
)

from .variants import (  # noqa: F401
    normalize_numeric,
    normalize_string,
    normalize_numeric_as_str,
    normalize_template_value,
    normalize_template_values,
    generate_variant_property_hash,
    find_duplicate_variant,
)

from .pricing import (belegfracht, load_cliche_multipliers,  # noqa: F401
                     load_frei_haus_schwelle, fracht_schon_berechnet, fracht_sperre,
                     rechnungsfracht)
from .datev import ensure_accounts, load_datev_config  # noqa: F401

from .weight_rules import (  # noqa: F401
    ASSIGNMENT_LISTS,
    normalize_product_key,
    rename_product_assignments,
    remove_product_assignments,
    read_weight_assignment,
    set_weight_assignment,
)

from .logistics import (  # noqa: F401
    get_price_calc_webhook_url,
    maskiere_webhook,
    get_transport_webhook_url,
    calculate_transport_cost,
    estimate_distance_from_postal_codes,
    calculate_volume,
)

from .inquiries import (  # noqa: F401
    deduplicate_inquiry_items,
    ensure_item_ids,
    prepare_inquiry_for_mongo,
)

from .attachments import (  # noqa: F401
    MAX_CUSTOMER_FILE_BYTES,
    ALLOWED_EXTENSIONS,
    DOCUMENT_SOURCES,
    attachment_label,
    default_display_name,
    content_hash,
    decode_file_data,
    is_allowed_filename,
    label_with_suffix,
    to_file_meta,
    to_attachment_ref,
    store_customer_file,
    relink_orphan_attachment,
    adopt_inline_attachments,
    resolve_attachment_contents,
    collect_usages_from_documents,
    build_file_usages,
    matches_query,
    PRINT_FILE_SOURCES,
    collect_print_files,
    filter_attachments_by_file_ids,
    resolve_selected_print_files,
)


from .templates import load_templates_for_items  # noqa: F401

from .responses import inline_pdf  # noqa: F401

from .confirmations import (  # noqa: F401
    quote_id_of,
    quote_position_numbers,
    find_confirmation_for_order,
    bestellung_der_ab_filter,
    ab_zur_bestellposition,
    ab_deckt_bestellung,
    ab_mit_den_positionen,
    adopt_orphan_confirmation,
    ab_anlage_sperre,
    confirmations_for_quote,
    order_positions_already_confirmed,
    angebotsposition,
    versandte_menge,
    ab_position_zur_verpackung,
    bestellmengen_der_rechnung,
    lade_bestellpositionen,
    lade_abs_zur_verpackung,
    ab_zur_verpackung,
)

from .sammelbestellung import quelle_der_bestellposition  # noqa: F401

from .mail_result import assert_mail_versendet  # noqa: F401

from .suche import MAX_SUCHLAENGE, praefix_muster, suchmuster  # noqa: F401

from .ids import MAX_ID_LAENGE, MAX_IDS, as_id, as_ids, optional_id  # noqa: F401

from .betraege import (invoice_gross, invoice_totals,  # noqa: F401
                       steuer_kunde, steuer_kunden, steuersatz)

from . import auskunft  # noqa: F401
from . import loeschen  # noqa: F401

from .nutzer import (  # noqa: F401
    NUTZER_FELDER, anzeigename, label as nutzer_label, mit_namen, namen_zu_ids,
)

from .versand import (  # noqa: F401
    BELEGARTEN, DOMAIN, FREEMAIL, FREI, INTERN, STAMM,
    VERSAND_HEBT, domain_von, empfaenger_liste, erlaubte_adressen, herkunft_von,
    markiere_versendet, protokoll,
    protokolliere, protokolliere_viele, pruefe_empfaenger,
    absender_des_nutzers, absender_anzeige,
    pruefe_empfaenger_liste, vorschau_empfaenger,
)

from .laufzettel import (  # noqa: F401
    angebots_id, kundenreferenz, laufzettel_der_position, laufzettel_der_positionen,
    laufzettel_zu_angebot, laufzettel_zu_beleg, rechnungsangaben,
)

from .projekt import gesetzte_projektnummer, projektnummer_der_anfrage  # noqa: F401

from .listen import (  # noqa: F401
    MAX_LISTE, MAX_VOLLSTAENDIG, STANDARD_LISTE, alle_dokumente, grenzen,
    jahr_filter, lesbare, such_filter, uebersicht, uebersicht_filter,
)

from .folders import (  # noqa: F401
    Ordnerart,
    assert_ordner_verwaltbar,
    assert_ordner_zuweisbar,
    ordner_routen,
    sichtbare_ordner_query,
)

from .merging import (  # noqa: F401
    reserviere_quellen,
    gib_quellen_frei,
    loese_sammelbeleg_auf,
    ANGEBOT_RUECKFALL,
    BESTELLUNG_RUECKFALL,
    status_nach_aufloesung,
)

from .audit import (  # noqa: F401
    AUDIT_CORE_FIELDS,
    build_item_audit_entries,
)

from .zahlen import (  # noqa: F401,E402
    NICHT_NEGATIV,
    assert_keine_negativen_betraege,
    negative_betraege,
)

from .vorgang import (  # noqa: F401,E402
    BESTELLT,
    STUFEN,
    ab_bestaetigen,
    angebot_bestellt,
    angebote_der_bestellung,
    hat_bestellung,
    vorgangsstaende,
)
