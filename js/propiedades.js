(() => {
  const grid = document.getElementById("listaPropiedades");
  const status = document.getElementById("estadoPropiedades");
  let properties = [];

  const normalize = (value) => String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/_/g, " ").toLowerCase().trim();
  const requestedType = normalize(new URLSearchParams(window.location.search).get("tipo"));
  const money = (value) => new Intl.NumberFormat(window.siteLanguage() === "en" ? "en-US" : "es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 }).format(Number(value) || 0);
  let translations = {};

  function shuffle(list) {
    const shuffled = [...list];
    for (let index = shuffled.length - 1; index > 0; index -= 1) {
      const randomIndex = Math.floor(Math.random() * (index + 1));
      [shuffled[index], shuffled[randomIndex]] = [shuffled[randomIndex], shuffled[index]];
    }
    return shuffled;
  }

  function render(list) {
    grid.replaceChildren();
    list.forEach((source) => {
      const property = window.localizeListing(source, "properties", translations);
      const card = document.createElement("article");
      card.className = "propiedad-card";
      const price = document.createElement("span");
      price.className = "precio";
      price.textContent = money(property.price);
      const image = document.createElement("img");
      image.src = (property.images || [])[0] || "logo.jpeg";
      image.alt = property.title || "Propiedad en venta";
      image.loading = "lazy";
      image.addEventListener("error", () => { image.src = "logo.jpeg"; }, { once: true });
      const title = document.createElement("h3");
      title.textContent = property.title || "Propiedad en venta";
      const reference = document.createElement("p");
      reference.className = "codigo-referencia";
      reference.textContent = `${window.siteLanguage() === "en" ? "Reference" : "Código"}: ${property.referenceCode || ""}`;
      const type = document.createElement("p");
      type.className = "tipo-propiedad";
      type.textContent = property.type || "Inmueble";
      const location = document.createElement("p");
      location.className = "ubicacion";
      location.textContent = [property.city, property.department].filter(Boolean).join(", ");
      const summary = document.createElement("p");
      summary.className = "resumen-propiedad";
      summary.textContent = property.summary || "";
      const link = document.createElement("a");
      link.className = "btn-ver";
      link.href = `propiedad.html?id=${encodeURIComponent(property.id)}`;
      link.textContent = window.siteText("Ver más");
      const shareImage = (property.images || [])[0];
      const shareUrl = window.sharePageUrl("propiedades", property.id, shareImage);
      const share = window.createShareActions(property.title || "Propiedad en venta", shareUrl, shareImage);
      card.append(price, image, title, reference, type, location, summary, link, share);
      grid.append(card);
    });
    status.textContent = window.siteLanguage() === "en"
      ? (list.length ? `${list.length} ${list.length === 1 ? "property" : "properties"} available.` : "No properties match those filters.")
      : (list.length ? `${list.length} propiedad${list.length === 1 ? "" : "es"} disponible${list.length === 1 ? "" : "s"}.` : "No encontramos propiedades con esos filtros.");
  }

  window.filtrarPropiedades = () => {
    const departmentSelect = document.getElementById("departamento");
    const department = departmentSelect.value ? normalize(departmentSelect.selectedOptions[0]?.textContent) : "";
    const city = normalize(document.getElementById("ciudad").value);
    const type = normalize(document.getElementById("tipo").value);
    const maxPrice = Number(document.getElementById("precioMax").value) || 0;
    const matchesType = (property) => {
      const propertyType = normalize(property.type);
      const searchable = normalize(`${property.title || ""} ${property.summary || ""} ${property.details || ""}`);
      if (!type) return true;
      if (type === "casa") return propertyType === "casa" || propertyType === "casa lote";
      if (type === "quinta") return /quinta|chalet|cabana|vacacional|campestre|casa de descanso/.test(searchable);
      if (type === "lote") return propertyType === "lote" || propertyType === "casa lote";
      return propertyType.includes(type);
    };
    const filtered = properties.filter((property) =>
      (!department || normalize(property.department).includes(department)) &&
      (!city || normalize(property.city).includes(city)) &&
      matchesType(property) &&
      (!maxPrice || Number(property.price) <= maxPrice)
    );
    render(filtered);
  };

  document.getElementById("ciudad").addEventListener("keydown", (event) => {
    if (event.key === "Enter") window.filtrarPropiedades();
  });
  ["departamento", "tipo", "precioMax"].forEach((id) => {
    document.getElementById(id).addEventListener("change", window.filtrarPropiedades);
  });

  Promise.all([
    fetch("data/propiedades.json", { cache: "no-store" }).then((response) => { if (!response.ok) throw new Error("No se pudo cargar el catálogo."); return response.json(); }),
    window.siteTranslationReady
  ])
    .then(([data, loadedTranslations]) => {
      properties = shuffle(Array.isArray(data) ? data : []);
      translations = loadedTranslations;
      window.filtrarPropiedades();
    })
    .catch(() => { status.textContent = window.siteLanguage() === "en" ? "The property catalog could not be loaded. Please refresh the page." : "No se pudo cargar el catálogo de propiedades. Intenta actualizar la página."; status.classList.add("error"); });

  document.addEventListener("site-language-change", () => window.filtrarPropiedades());

  const typeSelect = document.getElementById("tipo");
  const requestedOption = Array.from(typeSelect.options).find((option) => normalize(option.value) === requestedType);
  if (requestedOption) typeSelect.value = requestedOption.value;
})();

