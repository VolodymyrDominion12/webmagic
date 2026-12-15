(function () {
  function syncUtmFields() {
    var params = new URLSearchParams(window.location.search);
    var keys = ["utm_source", "utm_medium", "utm_campaign", "utm_term"];
    document.querySelectorAll("form[data-lead-form]").forEach(function (form) {
      keys.forEach(function (k) {
        var input = form.querySelector('input[name="' + k + '"]');
        if (input && params.get(k)) input.value = params.get(k);
      });
      var refInput = form.querySelector('input[name="referrer"]');
      if (refInput && document.referrer) refInput.value = document.referrer;
    });
  }

  document.addEventListener("click", function (ev) {
    var mobileNav = document.getElementById("mobile-nav");
    if (mobileNav && mobileNav.open) {
      if (ev.target.closest(".mobile-nav-panel a") || !ev.target.closest("#mobile-nav")) {
        mobileNav.open = false;
      }
    }

    var trigger = ev.target.closest("[data-prefill-site], [data-select-package]");
    if (!trigger) return;
    var form = document.querySelector("form[data-lead-form]");
    if (!form) return;

    var siteVal = trigger.getAttribute("data-prefill-site");
    if (siteVal) {
      var extraDetails = document.getElementById("cta-extra-details");
      if (extraDetails) extraDetails.open = true;
      var siteInput = form.querySelector('input[name="site_url"]');
      if (siteInput) siteInput.value = siteVal;
    }
    var auditVal = trigger.getAttribute("data-prefill-audit");
    if (auditVal) {
      var auditInput = form.querySelector('input[name="audit_run_id"]');
      if (auditInput) auditInput.value = auditVal;
    }
    var pkgVal = trigger.getAttribute("data-select-package");
    if (pkgVal) {
      var pkgInput = form.querySelector('input[name="selected_package"]');
      if (pkgInput) pkgInput.value = pkgVal;
      var pill = document.getElementById("selected-package-pill");
      var pillName = document.getElementById("selected-package-name");
      if (pill && pillName) {
        pillName.textContent = pkgVal;
        pill.hidden = false;
      }
    }
  });

  document.addEventListener("htmx:afterSwap", function (ev) {
    if (ev.target && ev.target.id === "lead-form-wrap") {
      var pill = document.getElementById("selected-package-pill");
      if (pill) pill.hidden = true;
    }
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      var mobileNav = document.getElementById("mobile-nav");
      if (mobileNav && mobileNav.open) mobileNav.open = false;
    }
  });

  /* ---------------------------------------------------------------------------
   * Analytics: provider-agnostic events.
   * Pushes to window.dataLayer (GA4 / GTM) and calls window.plausible when present.
   * Nothing is sent anywhere unless an analytics provider is configured.
   * ------------------------------------------------------------------------- */
  var ENTRY_CTA_KEY = "wm_entry_cta";

  function track(name, params) {
    params = params || {};
    try {
      if (typeof window.gtag === "function") {
        window.gtag("event", name, params);
      } else if (Array.isArray(window.dataLayer)) {
        window.dataLayer.push(Object.assign({ event: name }, params));
      }
      if (typeof window.plausible === "function") {
        window.plausible(name, { props: params });
      }
    } catch (e) {
      /* analytics must never break the page */
    }
  }

  /* Which page area a CTA lives in: the block's anchor id, or a named site area. */
  function ctaArea(el) {
    if (el.closest(".site-header")) return "header";
    if (el.closest(".mobile-sticky-cta")) return "mobile-sticky";
    if (el.closest(".site-footer")) return "footer";
    var section = el.closest("main section");
    if (!section) return "page";
    if (section.id) return section.id;
    var cls = (section.className || "").split(/\s+/).filter(function (c) {
      return c && c !== "section" && c !== "section-alt";
    });
    return cls[0] || "section";
  }

  function ctaLabel(el) {
    return (el.getAttribute("data-track") || el.textContent || "")
      .replace(/[→↗]/g, "")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 60);
  }

  function rememberEntryCta(value) {
    try {
      sessionStorage.setItem(ENTRY_CTA_KEY, value);
    } catch (e) {
      /* private mode: ignore */
    }
  }

  function readEntryCta() {
    try {
      return sessionStorage.getItem(ENTRY_CTA_KEY) || "";
    } catch (e) {
      return "";
    }
  }

  document.addEventListener(
    "click",
    function (ev) {
      var el = ev.target.closest("a.btn, a.situation-card, a.card-micro-cta, a.hero-proof-link, [data-track]");
      if (!el) return;
      var inLeadForm = !!el.closest("form[data-lead-form]");
      var href = el.getAttribute("href") || "";
      var area = ctaArea(el);
      var label = ctaLabel(el);
      var params = { cta_area: area, cta_text: label, cta_href: href.slice(0, 120) };

      if (/^https?:\/\/(t\.me|telegram\.me)\//.test(href)) {
        track("telegram_click", params);
      } else {
        track("cta_click", params);
      }
      if (!inLeadForm) rememberEntryCta(area + " · " + label);
    },
    true
  );

  /* Stamp the last CTA into the lead form just before HTMX serialises it. */
  document.addEventListener(
    "submit",
    function (ev) {
      var form = ev.target;
      if (form.matches && form.matches("form[data-lead-form]")) {
        var input = form.querySelector('input[name="entry_cta"]');
        if (input && !input.value) input.value = readEntryCta() || "direct";
        track("lead_form_submit", { entry_cta: input ? input.value : "" });
      } else if (form.matches && form.matches(".checker-form")) {
        track("audit_check_submit", { cta_area: ctaArea(form) });
      }
    },
    true
  );

  /* The lead form is replaced by the success fragment, so detect success on the wrapper. */
  document.addEventListener("htmx:afterSwap", function (ev) {
    var target = ev.target;
    if (target && target.id === "lead-form-wrap" && target.querySelector(".success-box")) {
      track("generate_lead", { entry_cta: readEntryCta() || "direct" });
    }
  });

  /* ---------------------------------------------------------------------------
   * Motion: scroll reveal + hero stat count-up.
   * Progressive enhancement only: content is fully visible without JS, with
   * prefers-reduced-motion, or without IntersectionObserver. The hero (LCP) is
   * never hidden.
   * ------------------------------------------------------------------------- */
  var REVEAL_SELECTOR = [
    "main > section:not(.hero) .section-header",
    ".bento-grid > *",
    ".grid-2 > *",
    ".grid-3 > *",
    ".process-timeline > *",
    ".risk-frame",
    ".compare-wrap",
    ".author-layout",
    ".faq-list",
    ".cta-strip",
    ".cta-grid",
    ".checker-box",
    ".reassurance-box",
    ".pricing-guarantee-bar"
  ].join(",");

  function prefersReducedMotion() {
    return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  function initReveal() {
    if (prefersReducedMotion() || !("IntersectionObserver" in window)) return;
    var items = Array.prototype.slice.call(document.querySelectorAll(REVEAL_SELECTOR));
    if (!items.length) return;

    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            var el = entry.target;
            el.classList.add("is-visible");
            observer.unobserve(el);
            /* Drop the reveal classes afterwards so hover transitions work normally again. */
            window.setTimeout(function () {
              el.classList.remove("reveal", "is-visible");
              el.style.removeProperty("--reveal-delay");
            }, 1000);
          }
        });
      },
      { rootMargin: "0px 0px -8% 0px", threshold: 0.08 }
    );

    items.forEach(function (el) {
      if (el.closest(".hero")) return;
      /* Elements with their own transform (e.g. the scaled pricing card) would jump. */
      if (window.getComputedStyle(el).transform !== "none") return;
      var siblings = el.parentElement ? el.parentElement.children : [];
      var index = Array.prototype.indexOf.call(siblings, el);
      el.style.setProperty("--reveal-delay", Math.min(Math.max(index, 0), 4) * 70 + "ms");
      el.classList.add("reveal");
      observer.observe(el);
    });
  }

  /* Animate "15+ років", "30 днів", "від 2 500 ₴" etc. Strings with zero or several
     numbers (e.g. "4–24 год", "0 грн") are left as they are. */
  var COUNT_RE = /^(\D*?)(\d{1,3}(?:[  ]\d{3})+|\d+)(\D*)$/;

  function formatNumber(n, grouped) {
    var s = String(n);
    return grouped ? s.replace(/\B(?=(\d{3})+(?!\d))/g, " ") : s;
  }

  function countUp(el) {
    var original = el.textContent.trim();
    var m = original.match(COUNT_RE);
    if (!m) return;
    var digits = m[2].replace(/[  ]/g, "");
    var target = parseInt(digits, 10);
    if (!target || target < 5) return;
    var grouped = m[2].length !== digits.length;
    var start = null;
    var duration = 1100;

    function frame(ts) {
      if (start === null) start = ts;
      var t = Math.min((ts - start) / duration, 1);
      var eased = 1 - Math.pow(1 - t, 3);
      el.textContent = m[1] + formatNumber(Math.round(target * eased), grouped) + m[3];
      if (t < 1) {
        window.requestAnimationFrame(frame);
      } else {
        el.textContent = original;
      }
    }
    window.requestAnimationFrame(frame);
  }

  function initCountUp() {
    if (prefersReducedMotion() || !("IntersectionObserver" in window)) return;
    var stats = document.querySelectorAll(".hero-stat-value");
    if (!stats.length) return;
    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            countUp(entry.target);
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.6 }
    );
    stats.forEach(function (el) {
      observer.observe(el);
    });
  }

  function init() {
    syncUtmFields();
    initReveal();
    initCountUp();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
