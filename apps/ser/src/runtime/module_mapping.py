"""Resolve project resources once; execution never consults mutable UI mappings."""
import json


def inventory_fingerprint(inventory):
    return json.dumps(sorted([[item['address'], sorted(item['capabilities']),
                               item.get('infrared_channels', 2 if item['address'] in (1, 2) else 1)]
                              for item in inventory]), separators=(',', ':'))


def resolve_program(program, inventory):
    from runtime.program import Program
    data = program.model_dump(exclude_none=True)
    resources = {item.id: item for item in program.module_resources}
    if len(resources) != len(program.module_resources):
        raise ValueError('IDs de recursos repetidos')
    if program.module_inventory and program.module_inventory != inventory_fingerprint(inventory):
        raise ValueError('O inventário mudou; revise o mapeamento dos módulos')
    available = {item['address']: item for item in inventory}
    occupied = set()
    for key, resource in resources.items():
        binding = program.module_bindings.get(key)
        if binding is None:
            raise ValueError(f'Associe “{resource.name}” a um módulo disponível')
        module = available.get(binding.address)
        if module is None or resource.kind not in module['capabilities']:
            raise ValueError(f'Módulo associado a “{resource.name}” ausente ou incompatível')
        channels = module.get('infrared_channels', 2 if binding.address in (1, 2) else 1)
        if resource.kind == 'infravermelho' and binding.channel >= channels:
            raise ValueError(f'Canal inválido em “{resource.name}”')
        physical = (binding.address, resource.kind, binding.channel if resource.kind == 'infravermelho' else 0)
        if physical in occupied:
            raise ValueError(f'Associação física repetida em “{resource.name}”')
        occupied.add(physical)
    if set(program.module_bindings) - resources.keys():
        raise ValueError('Associação para recurso não declarado')
    def visit(item):
        if isinstance(item, list):
            return [visit(child) for child in item]
        if not isinstance(item, dict):
            return item
        result = {key: visit(value) for key, value in item.items()}
        for field in ('address', 'right_address'):
            reference = item.get(field)
            if not isinstance(reference, str):
                continue
            if reference not in resources:
                raise ValueError(f'Recurso “{reference}” não está cadastrado no projeto')
            operation = item.get('operation', '')
            expected = ('infravermelho' if item.get('sensor') == 'infrared' else 'ambiental') if operation == 'module.read' else (
                'motor_de_passo' if operation.startswith('stepper.') else 'servomotor' if operation.startswith('servo.') else
                {'ir_pair': 'infravermelho', 'stepper': 'motor_de_passo', 'servo': 'servomotor', 'environment': 'ambiental'}.get(item.get('resource')) if operation == 'event.source' else None)
            if expected and resources[reference].kind != expected:
                raise ValueError(f'Recurso “{resources[reference].name}” incompatível com o bloco')
            binding = program.module_bindings[reference]
            result[field] = binding.address
            if item.get('operation') == 'module.read':
                result['channel'] = binding.channel
            if item.get('operation') == 'event.source' and item.get('resource') == 'ir_pair':
                result['left_channel' if field == 'address' else 'right_channel'] = binding.channel
        return result
    for key in ('operations', 'events', 'procedures'):
        data[key] = visit(data.get(key, []))
    return Program.model_validate(data)


def prepare_mapping(program, inventory, root):
    """Reuse this SER's approved profile, or only infer an unambiguous device."""
    import hashlib
    from pathlib import Path
    from runtime.program import Program
    key = program.module_mapping_key
    path = Path(root) / 'module-mappings' / (hashlib.sha256(key.encode()).hexdigest() + '.json') if key else None
    bindings = {name: item.model_dump() for name, item in program.module_bindings.items()}
    if program.module_resources and not bindings and path is not None and path.is_file():
        try:
            saved = json.loads(path.read_text())
            bindings = {item.id: saved[item.id] for item in program.module_resources if item.id in saved}
        except (OSError, ValueError, TypeError):
            bindings = {}
    for resource in program.module_resources:
        if resource.id in bindings:
            continue
        pending = [item for item in program.module_resources if item.kind == resource.kind and item.id not in bindings]
        candidates = []
        for module in inventory:
            if resource.kind not in module['capabilities']:
                continue
            channels = module.get('infrared_channels', 2 if module['address'] in (1, 2) else 1) if resource.kind == 'infravermelho' else 1
            for channel in range(channels):
                if not any(item.kind == resource.kind and bindings.get(item.id) == {'address': module['address'], 'channel': channel} for item in program.module_resources):
                    candidates.append({'address': module['address'], 'channel': channel})
        if len(pending) == len(candidates) == 1:
            bindings[resource.id] = candidates[0]
    candidate = Program.model_validate({**program.model_dump(), 'module_bindings': bindings})
    resolved = resolve_program(candidate, inventory)
    if path is not None and program.module_resources:
        import os
        import tempfile
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix='.map-')
        try:
            with os.fdopen(descriptor, 'w') as output:
                json.dump(bindings, output)
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return resolved
