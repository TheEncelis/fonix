from django.db import models
from django.utils.translation import get_language, gettext_lazy as _

from .text import catalog_slug, normalize_text, split_aliases


class LocalizedNameMixin(models.Model):
    name_uz = models.CharField(_("Name (Uzbek)"), max_length=120)
    name_ru = models.CharField(_("Name (Russian)"), max_length=120)
    name_en = models.CharField(_("Name (English)"), max_length=120)

    class Meta:
        abstract = True

    @property
    def name(self) -> str:
        lang = (get_language() or "uz")[:2]
        return getattr(self, f"name_{lang}", None) or self.name_uz

    def __str__(self):
        return self.name


class Region(LocalizedNameMixin):
    slug = models.SlugField(unique=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "name_uz"]
        verbose_name = _("Region")


class District(LocalizedNameMixin):
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name="districts")
    slug = models.SlugField()
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)

    class Meta:
        ordering = ["name_uz"]
        unique_together = [("region", "slug")]
        verbose_name = _("District")


class AliasMixin(models.Model):
    aliases = models.TextField(
        _("Search aliases"),
        blank=True,
        help_text=_("Comma-separated alternative spellings, e.g. ayfon, айфон, iphone"),
    )

    class Meta:
        abstract = True

    @property
    def alias_list(self) -> list[str]:
        return split_aliases(self.aliases)

    def search_terms(self) -> set[str]:
        terms = {normalize_text(self.name)}
        terms.update(normalize_text(a) for a in self.alias_list)
        return {t for t in terms if t}


class Brand(AliasMixin):
    name = models.CharField(_("Brand"), max_length=60, unique=True)
    slug = models.SlugField(unique=True)
    logo = models.FileField(_("Logo"), upload_to="brands/", blank=True,
                            help_text=_("SVG, PNG or WebP on a transparent background, up to 500 KB."))
    is_popular = models.BooleanField(_("Show on homepage"), default=False)
    is_active = models.BooleanField(_("Active"), default=True)
    order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("Brand")

    def __str__(self):
        return self.name

    @property
    def logo_url(self) -> str:
        """Logo URL with a version token, so a replaced logo is never served from browser cache."""
        if not self.logo:
            return ""
        try:
            version = int(self.logo.storage.get_modified_time(self.logo.name).timestamp())
        except (OSError, NotImplementedError):
            version = 0
        return f"{self.logo.url}?v={version}"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = catalog_slug(self.name)
        super().save(*args, **kwargs)


class PhoneModel(AliasMixin):
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE, related_name="models")
    name = models.CharField(_("Model"), max_length=80)
    slug = models.SlugField(max_length=100)
    release_year = models.PositiveSmallIntegerField(_("Release year"), null=True, blank=True)
    memory_options = models.CharField(
        _("Memory configurations"),
        max_length=200,
        blank=True,
        help_text=_("Comma-separated RAM/Storage pairs, e.g. 8/128, 8/256"),
    )
    is_active = models.BooleanField(_("Active"), default=True)
    order = models.PositiveSmallIntegerField(default=100)

    class Meta:
        ordering = ["brand__order", "order", "-release_year", "name"]
        unique_together = [("brand", "slug")]
        verbose_name = _("Phone model")

    def __str__(self):
        return self.full_name

    @property
    def full_name(self) -> str:
        return f"{self.brand.name} {self.name}"

    @property
    def memory_list(self) -> list[str]:
        return [m.strip() for m in self.memory_options.split(",") if m.strip()]

    def search_terms(self) -> set[str]:
        terms = super().search_terms()
        terms.add(normalize_text(self.full_name))
        return terms

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = catalog_slug(self.name)
        super().save(*args, **kwargs)
