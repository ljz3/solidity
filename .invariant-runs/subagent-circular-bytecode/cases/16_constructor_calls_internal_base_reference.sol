contract Base {
    function hidden() internal pure returns (bytes memory) {
        return type(Derived).creationCode;
    }
}

contract Derived is Base {
    bytes public code;

    constructor() {
        code = hidden();
    }

    function baseCode() public pure returns (bytes memory) {
        return type(Base).creationCode;
    }
}
