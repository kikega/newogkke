/**
 * OGKKE Cookie Consent Manager (LSSI-CE Art. 22.2, RGPD, LOPDGDD y Guía AEPD)
 * - Gestiona el banner de primera capa y el <dialog> nativo de configuración granular.
 * - Bloquea preventivamente cualquier categoría opcional (preferencias / tracking) hasta consentimiento expreso.
 * - Permite activar scripts diferidos (<script type="text/plain" data-cookie-category="...">)
 *   solo cuando el usuario autoriza la categoría, y limpia almacenamiento/cookies al revocar.
 */
(() => {
  const CONSENT_KEY = "ogkke_cookie_consent";
  const CONSENT_VERSION = 1;
  const MAX_AGE_MS = 365 * 24 * 60 * 60 * 1000; // 12 meses

  const TRACKING_COOKIE_PREFIXES = ["_ga", "_gid", "_gat", "_fbp", "_fbc", "_gcl_au"];

  function readConsent() {
    try {
      const raw = localStorage.getItem(CONSENT_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (
        !parsed ||
        parsed.version !== CONSENT_VERSION ||
        typeof parsed.timestamp !== "number" ||
        Date.now() - parsed.timestamp > MAX_AGE_MS
      ) {
        localStorage.removeItem(CONSENT_KEY);
        return null;
      }
      return {
        version: CONSENT_VERSION,
        timestamp: parsed.timestamp,
        necessary: true,
        preferences: Boolean(parsed.preferences),
        tracking: Boolean(parsed.tracking),
      };
    } catch {
      return null;
    }
  }

  function writeConsent(preferences, tracking) {
    const record = {
      version: CONSENT_VERSION,
      timestamp: Date.now(),
      necessary: true,
      preferences: Boolean(preferences),
      tracking: Boolean(tracking),
    };
    try {
      localStorage.setItem(CONSENT_KEY, JSON.stringify(record));
    } catch {
      // Si localStorage está deshabilitado por el navegador, mantenemos el estado en memoria
    }
    return record;
  }

  function clearOptionalPreferencesStorage() {
    try {
      localStorage.removeItem("color-scheme");
    } catch {
      // Ignorar si localStorage no está disponible
    }
    try {
      sessionStorage.removeItem("ogkke_table_page_size");
    } catch {
      // Ignorar si sessionStorage no está disponible
    }
  }

  function purgeTrackingCookies() {
    if (!document.cookie) return;
    const cookies = document.cookie.split(";");
    const hostParts = window.location.hostname.split(".");
    const domainCandidates = [window.location.hostname];
    if (hostParts.length >= 2) {
      domainCandidates.push("." + hostParts.slice(-2).join("."));
    }

    cookies.forEach((rawCookie) => {
      const name = rawCookie.split("=")[0].trim();
      if (!name) return;
      const isTracking = TRACKING_COOKIE_PREFIXES.some(
        (prefix) => name === prefix || name.startsWith(prefix + "_")
      );
      if (!isTracking) return;

      document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/; SameSite=Lax`;
      domainCandidates.forEach((domain) => {
        document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/; domain=${domain}; SameSite=Lax`;
      });
    });
  }

  function activateDeferredScripts(consent) {
    document
      .querySelectorAll('script[type="text/plain"][data-cookie-category]')
      .forEach((placeholder) => {
        const category = (placeholder.getAttribute("data-cookie-category") || "").toLowerCase();
        const allowed =
          category === "necessary" ||
          (category === "preferences" && consent.preferences) ||
          ((category === "tracking" || category === "analytics" || category === "marketing") &&
            consent.tracking);

        if (!allowed || placeholder.dataset.cookieLoaded === "true") return;

        const script = document.createElement("script");
        script.dataset.cookieLoaded = "true";
        for (const attr of placeholder.attributes) {
          if (attr.name === "type" || attr.name === "data-cookie-category") continue;
          script.setAttribute(attr.name, attr.value);
        }
        if (placeholder.textContent) {
          script.textContent = placeholder.textContent;
        }
        placeholder.dataset.cookieLoaded = "true";
        placeholder.replaceWith(script);
      });
  }

  function applyConsent(consent) {
    if (!consent.preferences) {
      clearOptionalPreferencesStorage();
    }
    if (!consent.tracking) {
      purgeTrackingCookies();
    } else {
      activateDeferredScripts(consent);
    }
    window.dispatchEvent(new CustomEvent("ogkke:consentchange", { detail: consent }));
  }

  function announceStatus(message) {
    const statusEl = document.getElementById("ogkkeCookieStatus");
    if (statusEl) {
      statusEl.textContent = "";
      window.setTimeout(() => {
        statusEl.textContent = message;
      }, 40);
    }
  }

  function initSwitchFallbacks() {
    const supportsNativeSwitch =
      typeof HTMLInputElement !== "undefined" && "switch" in HTMLInputElement.prototype;
    if (supportsNativeSwitch) return;

    document.querySelectorAll(".ogkke-switch-wrap").forEach((wrap) => {
      wrap.classList.add("is-fallback");
      const input = wrap.querySelector('input[type="checkbox"][switch]');
      if (input && !input.hasAttribute("role")) {
        input.setAttribute("role", "switch");
      }
    });
  }

  function initConsentCheckboxValidation() {
    const checkbox = document.getElementById("id_consentimiento_privacidad");
    if (!checkbox) return;

    const msg =
      "Debes marcar esta casilla para aceptar la Política de Privacidad y dar tu consentimiento.";

    checkbox.addEventListener("invalid", () => {
      checkbox.setCustomValidity(msg);
      checkbox.setAttribute("aria-invalid", "true");
    });

    checkbox.addEventListener("change", () => {
      checkbox.setCustomValidity("");
      if (checkbox.checked) {
        checkbox.removeAttribute("aria-invalid");
      }
    });
  }

  let currentConsent = readConsent();

  window.OGKKEConsent = {
    get() {
      return currentConsent ? { ...currentConsent } : null;
    },
    hasConsent(category) {
      if (category === "necessary") return true;
      if (!currentConsent) return false;
      if (category === "preferences") return Boolean(currentConsent.preferences);
      if (category === "tracking" || category === "analytics" || category === "marketing") {
        return Boolean(currentConsent.tracking);
      }
      return false;
    },
    save({ preferences = false, tracking = false } = {}) {
      currentConsent = writeConsent(preferences, tracking);
      applyConsent(currentConsent);
      return { ...currentConsent };
    },
    openSettings() {
      const dialog = document.getElementById("modalConfigCookies");
      if (dialog instanceof HTMLDialogElement && !dialog.open) {
        dialog.showModal();
      }
    },
  };

  document.addEventListener("DOMContentLoaded", () => {
    initSwitchFallbacks();
    initConsentCheckboxValidation();

    const banner = document.getElementById("ogkkeCookieBanner");
    const dialog = document.getElementById("modalConfigCookies");
    const prefToggle = document.getElementById("cookieTogglePreferences");
    const trackingToggle = document.getElementById("cookieToggleTracking");
    const trackingLabel = document.getElementById("cookieTrackingStateLabel");

    function updateTrackingLabel() {
      if (!trackingLabel || !trackingToggle) return;
      trackingLabel.textContent = trackingToggle.checked
        ? "Permitidas (sin rastreadores comerciales activos actualmente)"
        : "Bloqueadas / Desactivadas";
    }

    function syncDialogControls() {
      const state = currentConsent || { preferences: false, tracking: false };
      if (prefToggle) prefToggle.checked = Boolean(state.preferences);
      if (trackingToggle) trackingToggle.checked = Boolean(state.tracking);
      updateTrackingLabel();
    }

    function hideBanner() {
      if (banner) banner.hidden = true;
    }

    function closeDialog() {
      if (dialog instanceof HTMLDialogElement && dialog.open) {
        dialog.close();
      }
    }

    if (currentConsent) {
      hideBanner();
      applyConsent(currentConsent);
    } else if (banner) {
      banner.hidden = false;
    }

    syncDialogControls();

    trackingToggle?.addEventListener("change", updateTrackingLabel);

    // Al abrir el diálogo (ya sea declarativamente con commandfor o desde JS), sincronizar toggles
    if (dialog instanceof HTMLDialogElement) {
      dialog.addEventListener("toggle", () => {
        if (dialog.open) syncDialogControls();
      });
      dialog.addEventListener("close", () => {
        dialog.returnValue = "";
      });
    }

    document.addEventListener("click", (event) => {
      const trigger = event.target.closest('[commandfor="modalConfigCookies"]');
      if (trigger) {
        syncDialogControls();
      }

      const actionBtn = event.target.closest("[data-cookie-action]");
      if (!actionBtn) return;

      const action = actionBtn.getAttribute("data-cookie-action");
      if (action === "accept-all") {
        window.OGKKEConsent.save({ preferences: true, tracking: true });
        hideBanner();
        closeDialog();
        announceStatus("Preferencias de cookies guardadas: todas las categorías aceptadas.");
      } else if (action === "reject-optional") {
        window.OGKKEConsent.save({ preferences: false, tracking: false });
        hideBanner();
        closeDialog();
        announceStatus("Preferencias de cookies guardadas: solo cookies técnicas necesarias activas.");
      } else if (action === "save-preferences") {
        window.OGKKEConsent.save({
          preferences: Boolean(prefToggle?.checked),
          tracking: Boolean(trackingToggle?.checked),
        });
        hideBanner();
        closeDialog();
        announceStatus("Preferencias personalizadas de cookies guardadas correctamente.");
      }
    });
  });
})();
