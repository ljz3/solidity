contract Base {
    function derivedCode() public pure returns (bytes memory) {
        return type(Derived).runtimeCode;
    }
}

contract Derived is Base {
    function baseCode() public pure returns (bytes memory) {
        return type(Base).runtimeCode;
    }
}
