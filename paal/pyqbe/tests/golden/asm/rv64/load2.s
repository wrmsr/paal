.text
.balign 16
.globl f
f:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -48
	sd s1, 0(sp)
	add t0, fp, -12
	add s1, t0, 4
	li t0, 1432778632
	sw t0, -12(fp)
	li a0, 287475780
	call px
	li t0, 1432778632
	sw t0, -12(fp)
	li a0, 293046340
	call px
	li t0, 1432778632
	sw t0, -12(fp)
	li a0, 1719109700
	call px
	li t0, 1432778632
	sw t0, -12(fp)
	li a0, 287462758
	call px
	li t0, 0
	sw t0, -12(fp)
	li t0, 1432778632
	sw t0, 0(s1)
	li a0, 1719109632
	call px
	ld s1, 0(sp)
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type f, @function
.size f, .-f
/* end function f */

.section .note.GNU-stack,"",@progbits
