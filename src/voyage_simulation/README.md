# Voyage Simulation

## Assumptions
V1 will:
- Simulate steady sailing toward one waypoint.
- Assume constant wind and current over each leg or segment.
- Solve for boat speed through water and compass heading.
- Derive CTW, COG, leeway, apparent wind and ETA.
- Include aerodynamic forces from both sails.
- Include sideways and forward resistance from the vaka and ama.
- Report uncertainty and model-validity warnings.

V1 will exclude:
- Rudders
- Yaw-moment equilibrium
- Heel and pitch
- Acceleration and manoeuvres
- Waves
- Motor assistance
- Battery and solar-energy calculations
- Tacking and shunting route generation
- Obstacles and navigational hazards

## Coordinate systems
### Earth reference frame: 
East-North-Up (ENU)

### Boat reference frame: 
Starboard-Forward-Up
Boat-relative angles are measured from the boat's +y forward axis. Unless otherwise specified, positive boat-relative angles point toward starboard.

### Navigation angles:
All navigation-related angles are taken as clockwise from north. (Following compass directions)
- 0°: north
- 90°: east
- 180°: south
- 270°: west
For example, a heading of 30 degrees means that the boat is pointed 30 degrees to the right of the Northerly direction


## Inputs


## Assumptions
- Sails always in optimal position