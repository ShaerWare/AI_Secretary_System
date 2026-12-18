<script setup lang="ts">
// Demo → lead: the offline demo (admin/admin, #/demo, demo builds) is where a paid
// landing click lands, so it carries a way back to the landing's lead form.
// No utm on the link: the landing keeps the visitor's original ad attribution
// (localStorage.s24_src) and a new utm would overwrite it.
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { X } from "lucide-vue-next";
import { isDemoActive } from "@/api/client";
import { useAuthStore } from "@/stores/auth";

const { t } = useI18n();
const authStore = useAuthStore();
const KEY = "demo_banner_hidden";
const hidden = ref(sessionStorage.getItem(KEY) === "1");
const show = computed(() => !hidden.value && authStore.isAuthenticated && isDemoActive());
const leadUrl = "https://ai-sekretar24.ru/#lead";

function hide() {
  hidden.value = true;
  sessionStorage.setItem(KEY, "1");
}
</script>

<template>
  <div
    v-if="show"
    class="flex items-center gap-3 px-4 md:px-6 py-2 text-sm bg-primary text-primary-foreground"
  >
    <span class="flex-1 min-w-0">{{ t("demoBanner.text") }}</span>
    <a
      :href="leadUrl"
      class="shrink-0 rounded-md bg-background text-foreground px-3 py-1 font-medium hover:opacity-90 transition-opacity"
      >{{ t("demoBanner.cta") }}</a
    >
    <button
      class="shrink-0 p-1 rounded hover:bg-black/10"
      :title="t('demoBanner.close')"
      :aria-label="t('demoBanner.close')"
      @click="hide"
    >
      <X class="w-4 h-4" />
    </button>
  </div>
</template>
