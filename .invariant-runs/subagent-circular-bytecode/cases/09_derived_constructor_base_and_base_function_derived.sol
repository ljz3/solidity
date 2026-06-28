contract Base {
    function derivedCode() public pure returns (bytes memory) {
        return type(Derived).creationCode;
    }
}

contract Derived is Base {
    bytes public code;

    constructor() {
        code = type(Base).creationCode;
    }
}
