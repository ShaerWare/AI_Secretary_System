<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const model = defineModel<boolean>({ required: true })
const { t } = useI18n()
</script>

<template>
  <div class="flex items-center justify-between gap-3 p-3 bg-secondary rounded-lg">
    <div>
      <h4 class="font-medium">{{ t('universal.title') }}</h4>
      <p class="text-sm text-muted-foreground">{{ t('universal.hint') }}</p>
    </div>
    <button
      type="button"
      role="switch"
      :aria-checked="model"
      :aria-label="t('universal.title')"
      :class="[
        'relative w-11 h-6 rounded-full transition-colors shrink-0',
        model ? 'bg-green-500' : 'bg-gray-500',
      ]"
      @click="model = !model"
    >
      <span
        :class="[
          'absolute top-1 left-1 w-4 h-4 rounded-full bg-white transition-transform',
          model ? 'translate-x-5' : 'translate-x-0',
        ]"
      />
    </button>
  </div>
</template>
