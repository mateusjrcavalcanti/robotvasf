"""Read-only SPI v4 benchmark. Run with programs stopped; never moves actuators."""
import argparse
import json
import statistics
import time
import urllib.request
import urllib.error

from adapters.raspberry_pi.spi_modules import SpiModules


def measure(addresses, speeds, samples):
    results = []
    for speed in speeds:
        adapter = SpiModules(discover=False, speed_hz=speed)
        timings, errors = [], []
        try:
            for address in addresses:
                adapter.describe(address)  # Verify protocol/type before sampling.
            for _ in range(samples):
                for address in addresses:
                    started = time.monotonic()
                    try:
                        adapter.readings(address)
                        timings.append((time.monotonic() - started) * 1000)
                    except (OSError, LookupError, ValueError) as error:
                        errors.append({'address': address, 'error': str(error)})
            result = {'hz': speed, 'reads': len(timings), 'errors': errors[:10],
                      'error_count': len(errors), 'transport': dict(adapter.transport_metrics)}
            if timings:
                ordered = sorted(timings)
                result.update(mean_ms=round(statistics.mean(timings), 3),
                              p95_ms=round(ordered[min(len(ordered) - 1, int(len(ordered) * .95))], 3),
                              max_ms=round(max(timings), 3))
        except (OSError, LookupError, ValueError) as error:
            result = {'hz': speed, 'error': str(error), 'error_count': 1}
        finally:
            adapter.close()
        results.append(result)
    stable = [row['hz'] for row in results if not row.get('error_count') and not row.get('transport', {}).get('retries')]
    # Use a tested lower step as margin, not an untested interpolated frequency.
    return {'results': results, 'recommended_hz': stable[-2] if len(stable) >= 2 else stable[0] if stable else None,
            'applied': False, 'note': 'Leituras apenas; não altera o clock do serviço. Validar novamente ao adicionar placas/fios.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--addresses', default='3,8,9,16,32')
    parser.add_argument('--speeds', default='10000,20000,40000')
    parser.add_argument('--samples', type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.samples <= 10000:
        parser.error('samples deve estar entre 1 e 10000')
    try:
        addresses = [int(item, 0) for item in args.addresses.split(',')]
        speeds = sorted(set(int(item) for item in args.speeds.split(',')))
        from runtime.modules.catalog import module_at
        for address in addresses:
            module_at(address)
        if any(not 10000 <= speed <= 100000 for speed in speeds):
            raise ValueError('Speeds devem estar entre 10000 e 100000 Hz')
        try:
            with urllib.request.urlopen('http://127.0.0.1:8000/api/execution/view', timeout=2) as response:
                status = json.load(response)
            if status.get('execution', {}).get('status') == 'running':
                raise ValueError('Pare o programa antes de medir o SPI')
        except urllib.error.URLError as error:
            if not isinstance(error.reason, ConnectionRefusedError):
                raise ValueError('Não foi possível confirmar que a execução está parada') from error
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(measure(addresses, speeds, args.samples), ensure_ascii=False, indent=2))
