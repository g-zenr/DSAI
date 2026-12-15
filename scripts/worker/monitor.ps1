nvidia-smi --query-gpu=timestamp,name,memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv -l 1 | Tee-Object (Join-Path $PSScriptRoot 'gpu.csv')
