<template>
  <svg
    data-playing-eq
    xmlns="http://www.w3.org/2000/svg"
    width="24"
    height="24"
    viewBox="0 0 24 24"
    fill="currentColor"
    aria-hidden="true"
  >
    <rect class="sb-eq-bar sb-eq-bar-1" x="3.5" y="4" width="4" height="16" rx="1.5" />
    <rect class="sb-eq-bar sb-eq-bar-2" x="10" y="4" width="4" height="16" rx="1.5" />
    <rect class="sb-eq-bar sb-eq-bar-3" x="16.5" y="4" width="4" height="16" rx="1.5" />
  </svg>
</template>

<style scoped>
.sb-eq-bar {
  transform-box: fill-box;
  transform-origin: center bottom;
}

.sb-eq-bar-1 {
  animation: sb-eq-bar-low 0.85s ease-in-out -0.2s infinite alternate;
}

.sb-eq-bar-2 {
  animation: sb-eq-bar-mid 0.65s ease-in-out -0.5s infinite alternate;
}

.sb-eq-bar-3 {
  animation: sb-eq-bar-high 0.95s ease-in-out -0.1s infinite alternate;
}

@keyframes sb-eq-bar-low {
  0% {
    transform: scaleY(0.28);
  }
  50% {
    transform: scaleY(0.82);
  }
  100% {
    transform: scaleY(0.45);
  }
}

@keyframes sb-eq-bar-mid {
  0% {
    transform: scaleY(0.95);
  }
  50% {
    transform: scaleY(0.35);
  }
  100% {
    transform: scaleY(0.75);
  }
}

@keyframes sb-eq-bar-high {
  0% {
    transform: scaleY(0.5);
  }
  50% {
    transform: scaleY(0.92);
  }
  100% {
    transform: scaleY(0.3);
  }
}

@media (prefers-reduced-motion: reduce) {
  .sb-eq-bar-1,
  .sb-eq-bar-2,
  .sb-eq-bar-3 {
    animation: none;
  }
  .sb-eq-bar-1 {
    transform: scaleY(0.55);
  }
  .sb-eq-bar-2 {
    transform: scaleY(1);
  }
  .sb-eq-bar-3 {
    transform: scaleY(0.7);
  }
}
</style>
