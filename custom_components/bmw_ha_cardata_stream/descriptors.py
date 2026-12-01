"""BMW CarData descriptor mappings.

The descriptors are taken from BMW's own CarData documentation (telematics
data catalogue). Names, units and device classes were chosen for this
integration and checked against the data of a BMW i4; other models are
untested. Descriptors that are not listed here are ignored.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from .catalogue import CATALOGUE

from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolume,
)


@dataclass(frozen=True)
class DescriptorMeta:
    """Metadata for a BMW descriptor."""

    name: str
    entity_type: str = "sensor"
    device_class: Any = None
    state_class: Any = None
    unit: str | None = None
    icon: str | None = None
    true_value: Any = None
    numeric: bool = True
    value_multiplier: float | None = None
    # unit BMW delivers the value in, if it differs from `unit`
    # (used when a message carries no unit of its own)
    source_unit: str | None = None


DESCRIPTOR_MAP: dict[str, DescriptorMeta] = {

    # ================================================================
    # SOC & BATTERY MANAGEMENT
    # ================================================================
    "vehicle.drivetrain.batteryManagement.header": DescriptorMeta(
        name="SOC",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        unit=PERCENTAGE,
        icon="mdi:battery",
    ),
    "vehicle.drivetrain.batteryManagement.batterySizeMax": DescriptorMeta(
        name="HV Battery Size Max",
        device_class=SensorDeviceClass.ENERGY,
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        icon="mdi:battery",
    ),
    "vehicle.drivetrain.batteryManagement.maxEnergy": DescriptorMeta(
        name="HV Battery Max Energy",
        device_class=SensorDeviceClass.ENERGY,
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        icon="mdi:battery",
    ),
    "vehicle.drivetrain.electricEngine.hvsMaxEnergyAbsolute": DescriptorMeta(
        name="HV Battery Max Energy Absolute",
        device_class=SensorDeviceClass.ENERGY,
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        icon="mdi:battery",
    ),
    "vehicle.powertrain.electric.battery.stateOfCharge.target": DescriptorMeta(
        name="SOC Target",
        unit=PERCENTAGE,
        icon="mdi:battery-charging-high",
    ),
    "vehicle.powertrain.electric.battery.stateOfCharge.displayed": DescriptorMeta(
        name="SOC Displayed",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        unit=PERCENTAGE,
        icon="mdi:battery",
    ),
    "vehicle.powertrain.electric.battery.stateOfCharge.percent": DescriptorMeta(
        name="SOC Percent",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        unit=PERCENTAGE,
        icon="mdi:battery",
    ),

    # ================================================================
    # LOW-VOLTAGE BATTERY (12V)
    # ================================================================
    "vehicle.electricalSystem.battery.voltage": DescriptorMeta(
        name="12V Battery Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        unit=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    "vehicle.electricalSystem.battery.stateOfCharge": DescriptorMeta(
        name="12V Battery SOC",
        device_class=SensorDeviceClass.BATTERY,
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:car-battery",
    ),
    "vehicle.electricalSystem.battery.stateOfChargePlausibility": DescriptorMeta(
        name="12V Battery SOC Plausibility",
        unit=PERCENTAGE,
    ),
    "vehicle.electricalSystem.battery.serviceDemand.recharge": DescriptorMeta(
        name="12V Battery Recharge Needed",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.PROBLEM,
        true_value=1,
        icon="mdi:car-battery",
    ),
    "vehicle.electricalSystem.battery.serviceDemand.replace": DescriptorMeta(
        name="12V Battery Health",
        icon="mdi:car-battery",
    ),

    # ================================================================
    # CHARGING
    # ================================================================
    "vehicle.drivetrain.electricEngine.charging.status": DescriptorMeta(
        name="Charging Status",
        icon="mdi:ev-station",
        numeric=False,
    ),
    "vehicle.drivetrain.electricEngine.charging.hvStatus": DescriptorMeta(
        name="HV Charging Status",
        icon="mdi:lightning-bolt",
        numeric=False,
    ),
    "vehicle.drivetrain.electricEngine.charging.timeRemaining": DescriptorMeta(
        name="Charging Time Remaining",
        device_class=SensorDeviceClass.DURATION,
        unit=UnitOfTime.MINUTES,
        icon="mdi:timer-outline",
    ),
    "vehicle.drivetrain.electricEngine.charging.chargingMode": DescriptorMeta(
        name="Charging Mode",
        icon="mdi:car-electric",
        numeric=False,
    ),
    "vehicle.drivetrain.electricEngine.charging.isSingleImmediateCharging": DescriptorMeta(
        name="Single Immediate Charging",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:flash",
    ),
    "vehicle.drivetrain.electricEngine.charging.profile.mode": DescriptorMeta(
        name="Charging Profile Mode",
        icon="mdi:car-cog",
        numeric=False,
    ),
    "vehicle.drivetrain.electricEngine.charging.profile.climatizationActive": DescriptorMeta(
        name="Charging Profile Climatization",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:car-defrost-front",
    ),
    "vehicle.drivetrain.electricEngine.charging.profile.isRcpConfigComplete": DescriptorMeta(
        name="Charging Profile Configured",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:cog",
    ),
    "vehicle.drivetrain.electricEngine.charging.profile.timerType": DescriptorMeta(
        name="Charging Timer Type",
        icon="mdi:timer",
        numeric=False,
    ),
    "vehicle.powertrain.electric.battery.charging.status": DescriptorMeta(
        name="Battery Charging Status",
        icon="mdi:ev-station",
        numeric=False,
    ),
    "vehicle.powertrain.electric.battery.charging.power": DescriptorMeta(
        name="Charging Power",
        device_class=SensorDeviceClass.POWER,
        unit=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:lightning-bolt",
        source_unit="W",   # BMW catalogue: W
    ),
    "vehicle.powertrain.electric.battery.charging.estimatedTimeRemaining": DescriptorMeta(
        name="Charging Time Remaining (Estimated)",
        device_class=SensorDeviceClass.DURATION,
        unit=UnitOfTime.MINUTES,
        icon="mdi:timer-outline",
    ),
    "vehicle.powertrain.electric.battery.charging.targetCompletionTime": DescriptorMeta(
        name="Charging Target Time",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:clock-end",
    ),
    "vehicle.powertrain.electric.battery.charging.connector.locked": DescriptorMeta(
        name="Charging Connector Locked",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.LOCK,
        true_value=True,
        icon="mdi:lock",
    ),
    "vehicle.powertrain.electric.battery.charging.energyTotal": DescriptorMeta(
        name="Total Charged Energy",
        device_class=SensorDeviceClass.ENERGY,
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:battery-charging-100",
    ),
    "vehicle.powertrain.electric.battery.charging.acLimit.selected": DescriptorMeta(
        name="AC Limit Selected",
        device_class=SensorDeviceClass.CURRENT,
        unit=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:current-ac",
    ),
    "vehicle.powertrain.electric.battery.charging.acLimit.max": DescriptorMeta(
        name="AC Limit Max",
        device_class=SensorDeviceClass.CURRENT,
        unit=UnitOfElectricCurrent.AMPERE,
        icon="mdi:current-ac",
    ),
    "vehicle.powertrain.electric.battery.charging.acLimit.min": DescriptorMeta(
        name="AC Limit Min",
        device_class=SensorDeviceClass.CURRENT,
        unit=UnitOfElectricCurrent.AMPERE,
        icon="mdi:current-ac",
    ),
    "vehicle.powertrain.electric.battery.charging.acLimit.isActive": DescriptorMeta(
        name="AC Limit Active",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:current-ac",
    ),
    "vehicle.powertrain.electric.battery.charging.acousticLimit": DescriptorMeta(
        name="Charging Acoustic Limit",
        icon="mdi:volume-medium",
        numeric=False,
    ),
    "vehicle.powertrain.electric.battery.charging.preferenceSmartCharging": DescriptorMeta(
        name="Smart Charging Preference",
        icon="mdi:brain",
        numeric=False,
    ),
    "vehicle.powertrain.electric.chargingDuration.displayControl": DescriptorMeta(
        name="Charging Duration Display",
        icon="mdi:timer-outline",
        numeric=False,
    ),
    "vehicle.powertrain.electric.departureTime.displayControl": DescriptorMeta(
        name="Departure Time Display",
        icon="mdi:clock-time-four",
        numeric=False,
    ),

    # ================================================================
    # RANGE / CONSUMPTION
    # ================================================================
    "vehicle.drivetrain.electricEngine.kombiRemainingElectricRange": DescriptorMeta(
        name="Electric Range",
        device_class=SensorDeviceClass.DISTANCE,
        unit=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:map-marker-distance",
    ),
    "vehicle.drivetrain.lastRemainingRange": DescriptorMeta(
        name="Last Remaining Range",
        device_class=SensorDeviceClass.DISTANCE,
        unit=UnitOfLength.KILOMETERS,
        icon="mdi:map-marker-distance",
    ),
    "vehicle.drivetrain.avgElectricRangeConsumption": DescriptorMeta(
        name="Avg Electric Consumption",
        unit="kWh/100km",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:lightning-bolt",
    ),
    "vehicle.cabin.infotainment.navigation.remainingRange": DescriptorMeta(
        name="Remaining Range",
        device_class=SensorDeviceClass.DISTANCE,
        unit=UnitOfLength.KILOMETERS,
        icon="mdi:gas-station",
    ),

    # ================================================================
    # MILEAGE / SPEED / MOVEMENT
    # ================================================================
    "vehicle.vehicle.travelledDistance": DescriptorMeta(
        name="Total Distance",
        device_class=SensorDeviceClass.DISTANCE,
        unit=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:counter",
    ),
    "vehicle.vehicle.avgSpeed": DescriptorMeta(
        name="Avg Speed",
        device_class=SensorDeviceClass.SPEED,
        unit=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:speedometer",
    ),
    "vehicle.vehicle.avgAuxPower": DescriptorMeta(
        name="Avg Aux Power",
        device_class=SensorDeviceClass.POWER,
        unit=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:lightning-bolt",
    ),
    "vehicle.isMoving": DescriptorMeta(
        name="Moving",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.MOVING,
        true_value=True,
        icon="mdi:car",
        numeric=False,
    ),

    # ================================================================
    # GPS / LOCATION / NAVIGATION
    # ================================================================
    "vehicle.cabin.infotainment.navigation.currentLocation.latitude": DescriptorMeta(
        name="GPS Latitude",
        entity_type="hidden",
    ),
    "vehicle.cabin.infotainment.navigation.currentLocation.longitude": DescriptorMeta(
        name="GPS Longitude",
        entity_type="hidden",
    ),
    "vehicle.cabin.infotainment.navigation.currentLocation.heading": DescriptorMeta(
        name="Heading",
        unit="°",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:compass",
    ),
    "vehicle.cabin.infotainment.navigation.currentLocation.altitude": DescriptorMeta(
        name="Altitude",
        unit=UnitOfLength.METERS,
        icon="mdi:elevation-rise",
    ),
    "vehicle.cabin.infotainment.navigation.destinationSet.latitude": DescriptorMeta(
        name="Nav Destination Latitude",
        entity_type="hidden",
    ),
    "vehicle.cabin.infotainment.navigation.destinationSet.longitude": DescriptorMeta(
        name="Nav Destination Longitude",
        entity_type="hidden",
    ),
    "vehicle.cabin.infotainment.navigation.destinationSet.distance": DescriptorMeta(
        name="Nav Destination Distance",
        device_class=SensorDeviceClass.DISTANCE,
        unit=UnitOfLength.KILOMETERS,
        icon="mdi:map-marker-path",
    ),
    "vehicle.cabin.infotainment.navigation.pointsOfInterests.available": DescriptorMeta(
        name="Free POI Slots",
        icon="mdi:map-marker",
    ),
    "vehicle.cabin.infotainment.navigation.pointsOfInterests.max": DescriptorMeta(
        name="Max POI Slots",
        icon="mdi:map-marker-multiple",
    ),
    "vehicle.cabin.infotainment.isMobilePhoneConnected": DescriptorMeta(
        name="Mobile Phone Connected",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        true_value="ASN_isTrue",
        numeric=False,
    ),
    "vehicle.cabin.infotainment.displayUnit.distance": DescriptorMeta(
        name="Display Unit Distance",
        numeric=False,
    ),

    # ================================================================
    # SECURITY / ALARM SYSTEM
    # ================================================================
    "vehicle.vehicle.antiTheftAlarmSystem.alarm.isOn": DescriptorMeta(
        name="Anti Theft Alarm",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.SAFETY,
        true_value=True,
        icon="mdi:alarm-light",
    ),
    "vehicle.vehicle.antiTheftAlarmSystem.alarm.armStatus": DescriptorMeta(
        name="Alarm Arm Status",
        icon="mdi:shield-lock",
        numeric=False,
    ),
    "vehicle.vehicle.antiTheftAlarmSystem.alarm.activationTime": DescriptorMeta(
        name="Alarm Last Activation",
        icon="mdi:clock-alert",
        numeric=False,
    ),

    # ================================================================
    # CABIN DOORS
    # ================================================================
    "vehicle.cabin.door.status": DescriptorMeta(
        name="Doors Status",
        icon="mdi:car-door-lock",
        numeric=False,
    ),
    "vehicle.cabin.door.row1.driver.isOpen": DescriptorMeta(
        name="Door Driver Front",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.DOOR,
        true_value=True,
        icon="mdi:car-door",
    ),
    "vehicle.cabin.door.row1.passenger.isOpen": DescriptorMeta(
        name="Door Passenger Front",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.DOOR,
        true_value=True,
        icon="mdi:car-door",
    ),
    "vehicle.cabin.door.row2.driver.isOpen": DescriptorMeta(
        name="Door Driver Rear",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.DOOR,
        true_value=True,
        icon="mdi:car-door",
    ),
    "vehicle.cabin.door.row2.passenger.isOpen": DescriptorMeta(
        name="Door Passenger Rear",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.DOOR,
        true_value=True,
        icon="mdi:car-door",
    ),

    # ================================================================
    # CABIN WINDOWS
    # ================================================================
    "vehicle.cabin.window.row1.driver.status": DescriptorMeta(
        name="Window Driver Front",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.WINDOW,
        true_value="OPEN",
        numeric=False,
    ),
    "vehicle.cabin.window.row1.passenger.status": DescriptorMeta(
        name="Window Passenger Front",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.WINDOW,
        true_value="OPEN",
        numeric=False,
    ),
    "vehicle.cabin.window.row2.driver.status": DescriptorMeta(
        name="Window Driver Rear",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.WINDOW,
        true_value="OPEN",
        numeric=False,
    ),
    "vehicle.cabin.window.row2.passenger.status": DescriptorMeta(
        name="Window Passenger Rear",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.WINDOW,
        true_value="OPEN",
        numeric=False,
    ),

    # ================================================================
    # SUNROOF
    # ================================================================
    "vehicle.cabin.sunroof.overallStatus": DescriptorMeta(
        name="Sunroof Overall",
        icon="mdi:car-convertible",
        numeric=False,
    ),
    "vehicle.cabin.sunroof.tiltStatus": DescriptorMeta(
        name="Sunroof Tilt",
        icon="mdi:car-convertible",
        numeric=False,
    ),
    "vehicle.cabin.sunroof.relativePosition": DescriptorMeta(
        name="Sunroof Position",
        unit=PERCENTAGE,
        icon="mdi:car-convertible",
    ),
    "vehicle.cabin.sunroof.shade.position": DescriptorMeta(
        name="Sunroof Shade Position",
        unit=PERCENTAGE,
        icon="mdi:car-convertible",
    ),

    # ================================================================
    # BODY (Hood, Trunk, Charging Port, Flap)
    # ================================================================
    "vehicle.body.hood.isOpen": DescriptorMeta(
        name="Hood",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.OPENING,
        true_value=True,
        icon="mdi:car",
    ),
    "vehicle.body.trunk.isOpen": DescriptorMeta(
        name="Trunk",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.OPENING,
        true_value=True,
        icon="mdi:car-back",
    ),
    "vehicle.body.trunk.door.isOpen": DescriptorMeta(
        name="Trunk Door",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.OPENING,
        true_value=True,
        icon="mdi:car-back",
    ),
    "vehicle.body.trunk.left.door.isOpen": DescriptorMeta(
        name="Trunk Door Left",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.OPENING,
        true_value=True,
    ),
    "vehicle.body.trunk.right.door.isOpen": DescriptorMeta(
        name="Trunk Door Right",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.OPENING,
        true_value=True,
    ),
    "vehicle.body.trunk.upper.door.isOpen": DescriptorMeta(
        name="Trunk Door Upper",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.OPENING,
        true_value=True,
    ),
    "vehicle.body.trunk.window.isOpen": DescriptorMeta(
        name="Trunk Window",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.WINDOW,
        true_value=True,
    ),
    "vehicle.body.chargingPort.status": DescriptorMeta(
        name="Charging Port Status",
        icon="mdi:ev-plug-type2",
        numeric=False,
    ),
    "vehicle.body.chargingPort.isHospitalityActive": DescriptorMeta(
        name="Charging Port Hospitality",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:ev-plug-type2",
    ),
    "vehicle.body.flap.isPermanentlyUnlocked": DescriptorMeta(
        name="Flap Permanently Unlocked",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:fuel",
    ),

    # ================================================================
    # TIRES (kPa → bar via multiplier 0.01)
    # ================================================================
    "vehicle.chassis.axle.row1.wheel.left.tire.pressure": DescriptorMeta(
        name="Tire Pressure Front Left",
        device_class=SensorDeviceClass.PRESSURE,
        unit=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:car-tire-alert",
        value_multiplier=0.01,
    ),
    "vehicle.chassis.axle.row1.wheel.right.tire.pressure": DescriptorMeta(
        name="Tire Pressure Front Right",
        device_class=SensorDeviceClass.PRESSURE,
        unit=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:car-tire-alert",
        value_multiplier=0.01,
    ),
    "vehicle.chassis.axle.row2.wheel.left.tire.pressure": DescriptorMeta(
        name="Tire Pressure Rear Left",
        device_class=SensorDeviceClass.PRESSURE,
        unit=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:car-tire-alert",
        value_multiplier=0.01,
    ),
    "vehicle.chassis.axle.row2.wheel.right.tire.pressure": DescriptorMeta(
        name="Tire Pressure Rear Right",
        device_class=SensorDeviceClass.PRESSURE,
        unit=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:car-tire-alert",
        value_multiplier=0.01,
    ),
    "vehicle.chassis.axle.row1.wheel.left.tire.pressureTarget": DescriptorMeta(
        name="Tire Pressure Target FL",
        device_class=SensorDeviceClass.PRESSURE,
        unit=UnitOfPressure.BAR,
        value_multiplier=0.01,
        icon="mdi:car-tire-alert",
    ),
    "vehicle.chassis.axle.row1.wheel.right.tire.pressureTarget": DescriptorMeta(
        name="Tire Pressure Target FR",
        device_class=SensorDeviceClass.PRESSURE,
        unit=UnitOfPressure.BAR,
        value_multiplier=0.01,
        icon="mdi:car-tire-alert",
    ),
    "vehicle.chassis.axle.row2.wheel.left.tire.pressureTarget": DescriptorMeta(
        name="Tire Pressure Target RL",
        device_class=SensorDeviceClass.PRESSURE,
        unit=UnitOfPressure.BAR,
        value_multiplier=0.01,
        icon="mdi:car-tire-alert",
    ),
    "vehicle.chassis.axle.row2.wheel.right.tire.pressureTarget": DescriptorMeta(
        name="Tire Pressure Target RR",
        device_class=SensorDeviceClass.PRESSURE,
        unit=UnitOfPressure.BAR,
        value_multiplier=0.01,
        icon="mdi:car-tire-alert",
    ),

    # ================================================================
    # PRECONDITIONING / HVAC
    # ================================================================
    "vehicle.vehicle.preConditioning.activity": DescriptorMeta(
        name="Preconditioning Activity",
        icon="mdi:car-defrost-front",
        numeric=False,
    ),
    "vehicle.vehicle.preConditioning.error": DescriptorMeta(
        name="Preconditioning Error",
        icon="mdi:alert-circle-outline",
        numeric=False,
    ),
    "vehicle.vehicle.preConditioning.isRemoteEngineRunning": DescriptorMeta(
        name="Remote Engine Running",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:engine",
    ),
    "vehicle.vehicle.preConditioning.isRemoteEngineStartAllowed": DescriptorMeta(
        name="Remote Engine Start Allowed",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:engine",
    ),
    "vehicle.vehicle.preConditioning.remainingTime": DescriptorMeta(
        name="Preconditioning Remaining Time",
        device_class=SensorDeviceClass.DURATION,
        unit=UnitOfTime.MINUTES,
        icon="mdi:timer",
    ),
    "vehicle.cabin.hvac.preconditioning.status.comfortState": DescriptorMeta(
        name="Comfort State",
        icon="mdi:car-defrost-front",
        numeric=False,
    ),
    "vehicle.cabin.hvac.preconditioning.status.progress": DescriptorMeta(
        name="Preconditioning Progress",
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:progress-clock",
    ),
    "vehicle.cabin.hvac.preconditioning.status.remainingRunningTime": DescriptorMeta(
        name="Preconditioning Remaining Runtime",
        device_class=SensorDeviceClass.DURATION,
        unit=UnitOfTime.SECONDS,
        icon="mdi:timer-outline",
    ),
    "vehicle.cabin.hvac.preconditioning.status.rearDefrostActive": DescriptorMeta(
        name="Rear Defrost Active",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:car-defrost-rear",
    ),
    "vehicle.cabin.hvac.preconditioning.status.isExteriorMirrorHeatingActive": DescriptorMeta(
        name="Mirror Heating Active",
        entity_type="binary_sensor",
        true_value=True,
        icon="mdi:car-side",
    ),
    "vehicle.cabin.hvac.preconditioning.configuration.isRemoteEngineStartDisclaimer": DescriptorMeta(
        name="Remote Engine Start Disclaimer",
        entity_type="binary_sensor",
        true_value=True,
    ),
    "vehicle.cabin.hvac.preconditioning.configuration.directStartSettings.targetTemperature": DescriptorMeta(
        name="Preconditioning Target Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
    ),
    "vehicle.cabin.hvac.preconditioning.configuration.defaultSettings.targetTemperature": DescriptorMeta(
        name="Preconditioning Default Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
    ),

    # ================================================================
    # SEAT HEATING / COOLING
    # ================================================================
    "vehicle.cabin.seat.row1.driverSide.heating": DescriptorMeta(
        name="Seat Heating Driver Front",
        unit=PERCENTAGE,
        icon="mdi:car-seat-heater",
    ),
    "vehicle.cabin.seat.row1.passengerSide.heating": DescriptorMeta(
        name="Seat Heating Passenger Front",
        unit=PERCENTAGE,
        icon="mdi:car-seat-heater",
    ),
    "vehicle.cabin.seat.row2.driverSide.heating": DescriptorMeta(
        name="Seat Heating Driver Rear",
        unit=PERCENTAGE,
        icon="mdi:car-seat-heater",
    ),
    "vehicle.cabin.seat.row2.passengerSide.heating": DescriptorMeta(
        name="Seat Heating Passenger Rear",
        unit=PERCENTAGE,
        icon="mdi:car-seat-heater",
    ),
    "vehicle.cabin.seat.row3.driverSide.heating": DescriptorMeta(
        name="Seat Heating Driver Row3",
        unit=PERCENTAGE,
        icon="mdi:car-seat-heater",
    ),
    "vehicle.cabin.seat.row3.passengerSide.heating": DescriptorMeta(
        name="Seat Heating Passenger Row3",
        unit=PERCENTAGE,
        icon="mdi:car-seat-heater",
    ),
    "vehicle.cabin.seat.row1.driverSide.cooling": DescriptorMeta(
        name="Seat Cooling Driver Front",
        unit=PERCENTAGE,
        icon="mdi:car-seat-cooler",
    ),
    "vehicle.cabin.seat.row1.passengerSide.cooling": DescriptorMeta(
        name="Seat Cooling Passenger Front",
        unit=PERCENTAGE,
        icon="mdi:car-seat-cooler",
    ),
    "vehicle.cabin.seat.row2.driverSide.cooling": DescriptorMeta(
        name="Seat Cooling Driver Rear",
        unit=PERCENTAGE,
        icon="mdi:car-seat-cooler",
    ),
    "vehicle.cabin.seat.row2.passengerSide.cooling": DescriptorMeta(
        name="Seat Cooling Passenger Rear",
        unit=PERCENTAGE,
        icon="mdi:car-seat-cooler",
    ),
    "vehicle.cabin.seat.row3.driverSide.cooling": DescriptorMeta(
        name="Seat Cooling Driver Row3",
        unit=PERCENTAGE,
        icon="mdi:car-seat-cooler",
    ),
    "vehicle.cabin.seat.row3.passengerSide.cooling": DescriptorMeta(
        name="Seat Cooling Passenger Row3",
        unit=PERCENTAGE,
        icon="mdi:car-seat-cooler",
    ),
    "vehicle.cabin.steeringWheel.heating": DescriptorMeta(
        name="Steering Wheel Heating",
        unit=PERCENTAGE,
        icon="mdi:steering",
    ),

    # ================================================================
    # SERVICE / MAINTENANCE
    # ================================================================
    "vehicle.status.serviceTime.inspectionDateLegal": DescriptorMeta(
        name="Next Inspection Date",
        icon="mdi:wrench-clock",
        numeric=False,
    ),
    "vehicle.status.serviceDistance.next": DescriptorMeta(
        name="Service Distance",
        device_class=SensorDeviceClass.DISTANCE,
        unit=UnitOfLength.KILOMETERS,
        icon="mdi:wrench",
    ),
    "vehicle.status.serviceDistance.yellow": DescriptorMeta(
        name="Service Warning Distance",
        device_class=SensorDeviceClass.DISTANCE,
        unit=UnitOfLength.KILOMETERS,
        icon="mdi:wrench",
    ),
    "vehicle.status.conditionBasedServicesCount": DescriptorMeta(
        name="CBS Reports Max Count",
        icon="mdi:counter",
    ),
    "vehicle.service.preferredSevicePartner": DescriptorMeta(
        name="Preferred Service Partner",
        icon="mdi:account-wrench",
        numeric=False,
    ),
    # spelling used in BMW's catalogue
    "vehicle.sevice.preferredSevicePartner": DescriptorMeta(
        name="Preferred Service Partner",
        icon="mdi:account-wrench",
        numeric=False,
    ),

    # ================================================================
    # COMBUSTION ENGINE (PHEV)
    # ================================================================
    "vehicle.drivetrain.internalCombustionEngine.engine.ect": DescriptorMeta(
        name="Coolant Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    "vehicle.drivetrain.fuelSystem.level": DescriptorMeta(
        name="Fuel Level",
        unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gas-station",
    ),

    # ================================================================
    # SIM / CONNECTIVITY / VEHICLE INFO
    # ================================================================
    "vehicle.sim.status": DescriptorMeta(
        name="SIM Active",
        entity_type="binary_sensor",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        true_value=True,
        icon="mdi:sim",
    ),
    "vehicle.vehicle.timeSetting": DescriptorMeta(
        name="Time Setting",
        icon="mdi:clock",
        numeric=False,
    ),
    "vehicle.channel.ngtp.timeVehicle": DescriptorMeta(
        name="Vehicle Time",
        icon="mdi:clock",
        numeric=False,
    ),
}


def humanize_descriptor(descriptor: str) -> str:
    """Convert descriptor path to human-readable name (fallback)."""
    if descriptor.startswith("vehicle."):
        descriptor = descriptor[len("vehicle."):]

    parts = descriptor.split(".")
    result = []
    for part in parts:
        humanized = ""
        for i, char in enumerate(part):
            if i > 0 and char.isupper() and part[i - 1].islower():
                humanized += " "
            humanized += char
        result.append(humanized.title())

    return " ".join(result)


def descriptor_to_key(descriptor: str) -> str:
    """Convert descriptor path to a safe entity key."""
    if descriptor.startswith("vehicle."):
        descriptor = descriptor[len("vehicle."):]

    # not shortened: long catalogue paths differ only at their end
    return descriptor.replace(".", "_").lower()


# Listed above, but not (or no longer) part of BMW's telematics data catalogue
# (checked 11/2026). BMW rejects a container that names an unknown key, so
# these are left out of the REST container.
NOT_IN_CATALOGUE: frozenset[str] = frozenset(
    descriptor for descriptor in DESCRIPTOR_MAP if descriptor not in CATALOGUE
)

# Catalogue entries that are lists, files or served by dedicated endpoints:
# no sensor is created for them.
NO_ENTITY: frozenset[str] = frozenset(
    {
        "vehicle.look.image",
        "vehicle.vehicleIdentification.basicVehicleData",
        "vehicle.vehicleIdentification.connectedDriveContractList",
        "vehicle.powertrain.electric.battery.charging.history.sessionsList",
        "vehicle.powertrain.electric.battery.charging.settingsList",
        "vehicle.chassis.axle.wheel.tire.diagnosis",
    }
)

_NUMERIC_TYPES = frozenset(
    {"float", "double", "uint8", "uint16", "uint32", "int8", "int16", "int32"}
)

# catalogue unit -> (unit, device class, state class)
_MEASUREMENT = SensorStateClass.MEASUREMENT
_UNITS: dict[str, tuple[str, Any, Any]] = {
    "percent": (PERCENTAGE, None, _MEASUREMENT),
    "%": (PERCENTAGE, None, _MEASUREMENT),
    "km": (UnitOfLength.KILOMETERS, SensorDeviceClass.DISTANCE, None),
    "kwh": (UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY, None),
    "kw": (UnitOfPower.KILO_WATT, SensorDeviceClass.POWER, _MEASUREMENT),
    "w": (UnitOfPower.WATT, SensorDeviceClass.POWER, _MEASUREMENT),
    "v": (UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE, _MEASUREMENT),
    "a": (UnitOfElectricCurrent.AMPERE, SensorDeviceClass.CURRENT, _MEASUREMENT),
    "celsius": (UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE, _MEASUREMENT),
    "kpa": (UnitOfPressure.KPA, SensorDeviceClass.PRESSURE, _MEASUREMENT),
    "km/h": (UnitOfSpeed.KILOMETERS_PER_HOUR, SensorDeviceClass.SPEED, _MEASUREMENT),
    "min": (UnitOfTime.MINUTES, SensorDeviceClass.DURATION, None),
    "h": (UnitOfTime.HOURS, SensorDeviceClass.DURATION, None),
    "s": (UnitOfTime.SECONDS, SensorDeviceClass.DURATION, None),
    "l": (UnitOfVolume.LITERS, None, None),
    "degrees": ("°", None, None),
}

_BINARY_CLASSES: tuple[tuple[str, Any], ...] = (
    (".isPlugged", BinarySensorDeviceClass.PLUG),
    (".isOpen", BinarySensorDeviceClass.OPENING),
)


def _meta_from_catalogue(descriptor: str, unit: str | None, datatype: str | None) -> DescriptorMeta:
    """Sensor definition for a catalogue entry without a hand-written one."""
    name = humanize_descriptor(descriptor)
    if datatype == "boolean":
        device_class = next(
            (cls for suffix, cls in _BINARY_CLASSES if descriptor.endswith(suffix)), None
        )
        return DescriptorMeta(
            name=name, entity_type="binary_sensor", device_class=device_class, numeric=False
        )
    if datatype in _NUMERIC_TYPES or (unit and datatype is None):
        mapped = _UNITS.get((unit or "").lower())
        if mapped:
            return DescriptorMeta(
                name=name, unit=mapped[0], device_class=mapped[1], state_class=mapped[2]
            )
        return DescriptorMeta(name=name, unit=unit or None)   # "stars", "weeks" or none
    return DescriptorMeta(name=name, numeric=False)


def register_dynamic(descriptor: str, entity_type: str = "sensor") -> DescriptorMeta:
    """Definition for a descriptor BMW sends that is in neither list.

    It becomes a plain text sensor (or a binary sensor for true/false), named
    after its path. That way new BMW data shows up without an update.
    """
    meta = DESCRIPTOR_MAP.get(descriptor)
    if meta is None:
        if entity_type not in ("sensor", "binary_sensor"):
            entity_type = "sensor"
        meta = DescriptorMeta(
            name=humanize_descriptor(descriptor), entity_type=entity_type, numeric=False
        )
        DESCRIPTOR_MAP[descriptor] = meta
    return meta


def get_descriptor_meta(descriptor: str) -> DescriptorMeta | None:
    """Get metadata for a descriptor.

    Returns None if descriptor is unknown.
    """
    return DESCRIPTOR_MAP.get(descriptor)


# Everything else from BMW's catalogue (other models, combustion engines ...)
for _descriptor, (_unit, _datatype) in CATALOGUE.items():
    if _descriptor not in DESCRIPTOR_MAP and _descriptor not in NO_ENTITY:
        DESCRIPTOR_MAP[_descriptor] = _meta_from_catalogue(_descriptor, _unit, _datatype)

# Keys requested from the REST API (BMW rejects keys it does not know).
# NO_ENTITY keys are left out: nothing would show them, and the image and
# lists only cost transfer.
CONTAINER_DESCRIPTORS: list[str] = sorted(
    descriptor for descriptor in CATALOGUE if descriptor not in NO_ENTITY
)
