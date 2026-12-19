{{/* Common helpers */}}

{{- define "sarjan.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "sarjan.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name (include "sarjan.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}
