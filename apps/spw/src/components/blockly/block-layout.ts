/** Short rows, keeping the original field/input names and execution contract. */
export type BlockRow = { message: string; args: string[] };
const row = (message: string, ...args: string[]): BlockRow => ({ message, args });
const region = [row("X (%) %1", "X"), row("Y (%) %1", "Y"), row("Largura (%) %1", "WIDTH"), row("Altura (%) %1", "HEIGHT")];
const pairedRegion = [
  row("X (%) %1   Y (%) %2\n", "X", "Y"),
  row("Largura (%) %1   Altura (%) %2\n", "WIDTH", "HEIGHT"),
];
export const compactLayouts: Record<string, BlockRow[]> = {
  vision_color_region: [row("Cor %1: %2\n", "TARGET", "METRIC"), ...pairedRegion],
  vision_line_region: [row("Linha %1: %2\n", "POLARITY", "METRIC"), row("Limiar %1\n", "THRESHOLD"), ...pairedRegion],
  vision_segment_region: [row("Máscara %1: %2", "CLASS", "METRIC"), ...region],
  vision_track_region: [row("%1 %2 região?", "CLASS", "METRIC"), ...region],
  event_when_track_region: [row("Quando %1 %2 região", "CLASS", "METRIC"), ...region, row("faça %1", "DO")],
  vision_classify_region: [row("Classificar região"), ...region],
  module_servo_position: [row("Servo %1: %2", "ADDRESS", "MODE"), row("Ângulo %1 °", "VALUE"), row("Lado %1", "SIDE")],
  module_stepper_run: [row("Motor %1 girar %2 sentido %3", "ADDRESS", "MODE", "DIRECTION"), row("Duração %1 s", "SECONDS"), row("Velocidade %1 meios-passos/s", "SPEED"), row("Aceleração %1 meios-passos/s²", "ACCELERATION")],
  module_stepper_move: [row("Motor %1 mover %2 %3", "ADDRESS", "VALUE", "UNIT")],
  vision_class_top: [row("Classificação: %1", "METRIC"), row("Classe %1", "TARGET"), row("Quantidade %1", "COUNT")],
  display_show_camera: [row("Câmera %1", "ACTION"), row("Detecções %1", "OVERLAY"), row("Confiança %1 %", "MIN_CONF")],
  display_set_position_preset: [row("Posição %1", "POS"), row("X (px) %1", "X"), row("Y (px) %1", "Y")],
  vision_object_sees: [row("Detecta %1?", "CLASS"), row("Identificar por %1", "LABEL_MODE"), row("Expressão %1", "OBJECT")],
  vision_object_count: [row("Quantidade de %1", "CLASS"), row("Identificar por %1", "LABEL_MODE"), row("Expressão %1", "OBJECT")],
  event_when_temperature: [row("Quando temperatura de %1", "ADDRESS"), row("%1 %2 °C", "COMPARE", "LIMIT"), row("Disparar ao %1", "TRANSITION"), row("faça %1", "DO")],
  event_when_humidity: [row("Quando umidade de %1", "ADDRESS"), row("%1 %2 %", "COMPARE", "LIMIT"), row("Disparar ao %1", "TRANSITION"), row("faça %1", "DO")],
  event_when_light: [row("Quando luz de %1", "ADDRESS"), row("%1 · limite %2 %", "LEVEL", "LIMIT"), row("Disparar ao %1", "TRANSITION"), row("faça %1", "DO")],
  event_when_ir_detected: [row("Quando IR %1 %2", "ADDRESS", "TRANSITION"), row("faça %1", "DO")],
  event_when_ir_pair_changed: [row("Quando presença mudar"), row("IR esquerdo %1", "LEFT"), row("IR direito %1", "RIGHT"), row("faça %1", "DO")],
  vision_pose_angle: [row("Ângulo do corpo (°)"), row("Ponto A %1", "POINT"), row("Vértice B %1", "POINT_B"), row("Ponto C %1", "POINT_C")],
  event_when_tracking_changed: [row("Quando rastro de %1 mudar", "CLASS"), row("Métrica %1", "METRIC"), row("Variação mínima %1", "DELTA"), row("faça %1", "DO")],
  event_when_segment_area: [row("Quando máscara de %1 ocupar", "CLASS"), row("Mais de %1 %", "LIMIT"), row("Disparar ao %1", "TRANSITION"), row("faça %1", "DO")],
  event_when_imu_orientation_changed: [row("Quando orientação %1 mudar", "AXIS"), row("Variação mínima %1 °", "DELTA"), row("faça %1", "DO")],
  event_when_imu_acceleration_changed: [row("Quando aceleração %1 mudar", "AXIS"), row("Variação mínima %1 m/s²", "DELTA"), row("faça %1", "DO")],
  event_when_imu_gyroscope_changed: [row("Quando giro %1 mudar", "AXIS"), row("Variação mínima %1 °/s", "DELTA"), row("faça %1", "DO")],
  event_when_stepper_state: [row("Quando passo %1 %2", "ADDRESS", "STATE"), row("faça %1", "DO")],
  event_when_servo_state: [row("Quando servo %1 %2", "ADDRESS", "STATE"), row("faça %1", "DO")],
  event_when_environment_state: [row("Quando ambiental %1 %2", "ADDRESS", "STATE"), row("faça %1", "DO")],
  learning_temperature: [row("Temperatura de %1 %2 %3 °C?", "ADDRESS", "COMPARE", "LIMIT")],
  learning_humidity: [row("Umidade de %1 %2 %3 %?", "ADDRESS", "COMPARE", "LIMIT")],
  learning_light: [row("Luz de %1 %2 · limite %3 %?", "ADDRESS", "LEVEL", "LIMIT")],
  module_infrared: [row("IR %1 detecta?", "ADDRESS"), row("Canal %1", "CHANNEL")],
};
